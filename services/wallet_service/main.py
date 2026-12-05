"""Agent wallet: balance, debit, refund, top-up and an append-only ledger."""

import math
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from common.db import make_engine, make_session_factory, startup_lock, wait_for_database
from common.errors import APIError
from common.web import create_app, internal_token_guard
from wallet_service import seed
from wallet_service.models import Base, LedgerEntry, Wallet
from wallet_service.schemas import (
    MoneyMovement,
    TransactionOut,
    TransactionPage,
    WalletCreate,
    WalletOut,
)

DEBIT, REFUND, TOPUP = "DEBIT", "REFUND", "TOPUP"

engine = make_engine(os.environ.get("DATABASE_URL", "sqlite://"))
SessionFactory = make_session_factory(engine)


def _startup() -> None:
    wait_for_database(engine)
    with startup_lock(engine, "wallet-service-startup"):
        Base.metadata.create_all(engine)
        with SessionFactory() as session:
            if not session.scalar(select(func.count()).select_from(Wallet)):
                seed.reset(session)


app = create_app(
    "wallet-service",
    "Wallet Service",
    "Agent wallets and the transaction ledger. Internal: requires X-Internal-Token.",
    startup=_startup,
)
guard = [Depends(internal_token_guard())]


def get_session() -> Iterator[Session]:
    with SessionFactory() as session:
        yield session


def money(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def find_wallet(session: Session, agent_id: str, *, lock: bool = False) -> Wallet:
    stmt = select(Wallet).where(Wallet.agent_id == agent_id)
    wallet = session.scalar(stmt.with_for_update() if lock else stmt)
    if wallet is None:
        raise APIError(404, "WALLET_NOT_FOUND", f"No wallet for agent {agent_id}")
    return wallet


def find_entry(session: Session, agent_id: str, kind: str, reference: str) -> LedgerEntry | None:
    return session.scalar(
        select(LedgerEntry).where(
            LedgerEntry.agent_id == agent_id,
            LedgerEntry.type == kind,
            LedgerEntry.reference == reference,
        )
    )


def total_for_booking(session: Session, agent_id: str, kind: str, booking_ref: str) -> Decimal:
    total = session.scalar(
        select(func.coalesce(func.sum(LedgerEntry.amount), 0)).where(
            LedgerEntry.agent_id == agent_id,
            LedgerEntry.type == kind,
            LedgerEntry.booking_ref == booking_ref,
        )
    )
    return Decimal(total)


def new_balance(session: Session, wallet: Wallet, kind: str, body: MoneyMovement) -> Decimal:
    amount = money(body.amount)
    if kind == DEBIT:
        if wallet.balance < amount:
            raise APIError(
                402,
                "INSUFFICIENT_FUNDS",
                "Wallet balance is too low for this booking",
                {"balance": float(wallet.balance), "required": float(amount)},
            )
        return wallet.balance - amount
    if kind == REFUND:
        if not body.booking_ref:
            raise APIError(422, "VALIDATION_ERROR", "booking_ref is required for refunds")
        debited = total_for_booking(session, wallet.agent_id, DEBIT, body.booking_ref)
        refunded = total_for_booking(session, wallet.agent_id, REFUND, body.booking_ref)
        if refunded + amount > debited:
            raise APIError(
                409,
                "REFUND_EXCEEDS_DEBIT",
                "Refunds for a booking cannot exceed what was charged for it",
                {"debited": float(debited), "already_refunded": float(refunded)},
            )
    return wallet.balance + amount


def move_money(
    session: Session, agent_id: str, kind: str, body: MoneyMovement, response: Response
) -> TransactionOut:
    """Idempotent on (agent, type, reference): a replay returns the original entry with 200."""
    wallet = find_wallet(session, agent_id, lock=True)  # serialises money movement per agent
    existing = find_entry(session, agent_id, kind, body.reference)
    if existing is not None:
        session.rollback()
        response.status_code = 200
        return TransactionOut.of(existing)
    balance = new_balance(session, wallet, kind, body)
    entry = LedgerEntry(
        agent_id=agent_id,
        type=kind,
        amount=money(body.amount),
        balance_after=balance,
        reference=body.reference,
        booking_ref=body.booking_ref,
        description=body.description,
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    wallet.balance = balance
    wallet.updated_at = datetime.now(UTC).replace(tzinfo=None)
    session.add(entry)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        response.status_code = 200
        replay = find_entry(session, agent_id, kind, body.reference)
        if replay is None:
            raise
        return TransactionOut.of(replay)
    response.status_code = 201
    return TransactionOut.of(entry)


@app.post("/wallets", response_model=WalletOut, status_code=201, dependencies=guard)
def create_wallet(body: WalletCreate, session: Session = Depends(get_session)) -> WalletOut:
    if session.get(Wallet, body.agent_id) is not None:
        raise APIError(409, "WALLET_EXISTS", f"Wallet for {body.agent_id} already exists")
    wallet = Wallet(
        agent_id=body.agent_id,
        balance=money(body.initial_balance),
        currency="INR",
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    session.add(wallet)
    if wallet.balance > 0:
        session.add(
            LedgerEntry(
                agent_id=body.agent_id,
                type=TOPUP,
                amount=wallet.balance,
                balance_after=wallet.balance,
                reference="OPENING-BALANCE",
                description="Opening balance",
                created_at=datetime.now(UTC).replace(tzinfo=None),
            )
        )
    session.commit()
    return WalletOut.of(wallet)


@app.get("/wallets/{agent_id}", response_model=WalletOut, dependencies=guard)
def get_wallet(agent_id: str, session: Session = Depends(get_session)) -> WalletOut:
    return WalletOut.of(find_wallet(session, agent_id))


@app.post("/wallets/{agent_id}/debit", response_model=TransactionOut, dependencies=guard)
def debit(
    agent_id: str, body: MoneyMovement, response: Response, session: Session = Depends(get_session)
) -> TransactionOut:
    return move_money(session, agent_id, DEBIT, body, response)


@app.post("/wallets/{agent_id}/refund", response_model=TransactionOut, dependencies=guard)
def refund(
    agent_id: str, body: MoneyMovement, response: Response, session: Session = Depends(get_session)
) -> TransactionOut:
    return move_money(session, agent_id, REFUND, body, response)


@app.post("/wallets/{agent_id}/topup", response_model=TransactionOut, dependencies=guard)
def topup(
    agent_id: str, body: MoneyMovement, response: Response, session: Session = Depends(get_session)
) -> TransactionOut:
    return move_money(session, agent_id, TOPUP, body, response)


@app.get("/wallets/{agent_id}/transactions", response_model=TransactionPage, dependencies=guard)
def transactions(
    agent_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    booking_ref: str | None = None,
    session: Session = Depends(get_session),
) -> TransactionPage:
    find_wallet(session, agent_id)
    filters = [LedgerEntry.agent_id == agent_id]
    if booking_ref:
        filters.append(LedgerEntry.booking_ref == booking_ref)
    total = session.scalar(select(func.count()).select_from(LedgerEntry).where(*filters)) or 0
    rows = session.scalars(
        select(LedgerEntry)
        .where(*filters)
        .order_by(LedgerEntry.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return TransactionPage(
        items=[TransactionOut.of(row) for row in rows],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=math.ceil(total / page_size) if total else 0,
    )

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from wallet_service.models import LedgerEntry, Wallet


def _utc(value: datetime | None) -> datetime:
    value = value or datetime.now(UTC).replace(tzinfo=None)
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class WalletCreate(BaseModel):
    agent_id: str = Field(min_length=1, max_length=20)
    initial_balance: float = Field(default=0, ge=0, le=1_000_000_000)


class WalletOut(BaseModel):
    agent_id: str
    balance: float
    currency: str
    updated_at: datetime

    @classmethod
    def of(cls, wallet: Wallet) -> "WalletOut":
        return cls(
            agent_id=wallet.agent_id,
            balance=float(wallet.balance),
            currency=wallet.currency,
            updated_at=_utc(wallet.updated_at),
        )


class MoneyMovement(BaseModel):
    amount: float = Field(gt=0, le=100_000_000)
    reference: str = Field(min_length=1, max_length=80)
    booking_ref: str | None = Field(default=None, max_length=40)
    description: str = Field(default="", max_length=200)


class TransactionOut(BaseModel):
    id: int
    agent_id: str
    type: str
    amount: float
    balance_after: float
    reference: str
    booking_ref: str | None
    description: str
    created_at: datetime

    @classmethod
    def of(cls, entry: LedgerEntry) -> "TransactionOut":
        return cls(
            id=entry.id,
            agent_id=entry.agent_id,
            type=entry.type,
            amount=float(entry.amount),
            balance_after=float(entry.balance_after),
            reference=entry.reference,
            booking_ref=entry.booking_ref,
            description=entry.description,
            created_at=_utc(entry.created_at),
        )


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    page: int
    page_size: int
    total: int
    total_pages: int

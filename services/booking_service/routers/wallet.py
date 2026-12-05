"""Backend-for-frontend view of the agent's own wallet. The wallet service itself is internal;
the portal only ever sees the logged-in agent's data through these routes."""

from fastapi import APIRouter, Depends, Query

from booking_service.auth import current_agent
from booking_service.clients import WalletClient
from booking_service.deps import get_wallet
from booking_service.models import Agent
from booking_service.schemas import TransactionOut, TransactionPage, WalletOut

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get("", response_model=WalletOut)
def my_wallet(
    agent: Agent = Depends(current_agent), wallet: WalletClient = Depends(get_wallet)
) -> WalletOut:
    data = wallet.get_wallet(agent.id)
    return WalletOut(agent_id=data["agent_id"], balance=data["balance"], currency=data["currency"])


@router.get("/transactions", response_model=TransactionPage)
def my_transactions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    agent: Agent = Depends(current_agent),
    wallet: WalletClient = Depends(get_wallet),
) -> TransactionPage:
    data = wallet.transactions(agent.id, page, page_size)
    return TransactionPage(
        items=[TransactionOut.model_validate(item) for item in data["items"]],
        page=data["page"],
        page_size=data["page_size"],
        total=data["total"],
        total_pages=data["total_pages"],
    )

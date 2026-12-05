"""Test-support endpoints. Only mounted when TEST_HOOKS=true and guarded by X-Admin-Token.
They let each test create its own isolated agent with a known balance, which is what makes
the suite parallel-safe."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from booking_service.auth import hash_password
from booking_service.clients import WalletClient
from booking_service.config import settings
from booking_service.deps import get_session, get_wallet
from booking_service.models import Agent
from booking_service.schemas import AgentCreate, AgentCreated
from common.errors import APIError
from common.web import require_token


def admin_guard(x_admin_token: str | None = Header(default=None)) -> None:
    require_token(x_admin_token, settings.admin_token, "X-Admin-Token")


router = APIRouter(prefix="/admin", tags=["test-support"], dependencies=[Depends(admin_guard)])


@router.post("/agents", response_model=AgentCreated, status_code=201)
def create_agent(
    body: AgentCreate,
    session: Session = Depends(get_session),
    wallet: WalletClient = Depends(get_wallet),
) -> AgentCreated:
    email = body.email.lower()
    if session.scalar(select(Agent).where(Agent.email == email)):
        raise APIError(409, "AGENT_EXISTS", f"{email} is already registered")
    agent = Agent(
        id=f"AGT{uuid.uuid4().hex[:10].upper()}",
        email=email,
        name=body.name,
        agency_name=body.agency_name,
        password_hash=hash_password(body.password),
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    session.add(agent)
    session.commit()
    try:
        created = wallet.create_wallet(agent.id, body.initial_balance)
    except APIError:
        session.delete(agent)
        session.commit()
        raise
    return AgentCreated(
        id=agent.id,
        email=agent.email,
        name=agent.name,
        agency_name=agent.agency_name,
        balance=created["balance"],
    )

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from booking_service.auth import create_token, current_agent, verify_password
from booking_service.deps import get_session
from booking_service.models import Agent
from booking_service.schemas import AgentOut, LoginIn, TokenOut
from common.errors import APIError

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, session: Session = Depends(get_session)) -> TokenOut:
    agent = session.scalar(select(Agent).where(Agent.email == body.email.lower()))
    if agent is None or not verify_password(body.password, agent.password_hash):
        raise APIError(401, "INVALID_CREDENTIALS", "Email or password is incorrect")
    token, expires_in = create_token(agent.id)
    return TokenOut(access_token=token, expires_in=expires_in, agent=AgentOut.of(agent))


@router.get("/me", response_model=AgentOut)
def me(agent: Agent = Depends(current_agent)) -> AgentOut:
    return AgentOut.of(agent)

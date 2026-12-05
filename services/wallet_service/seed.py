"""Reset wallets to the seeded balances: `python -m wallet_service.seed`."""

from datetime import UTC, datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from common.seed_agents import ALL_AGENTS
from wallet_service.models import LedgerEntry, Wallet


def reset(session: Session) -> dict[str, int]:
    now = datetime.now(UTC).replace(tzinfo=None)
    session.execute(delete(LedgerEntry))
    session.execute(delete(Wallet))
    for agent in ALL_AGENTS:
        session.add(
            Wallet(agent_id=agent.id, balance=agent.balance, currency="INR", updated_at=now)
        )
        session.add(
            LedgerEntry(
                agent_id=agent.id,
                type="TOPUP",
                amount=agent.balance,
                balance_after=agent.balance,
                reference="OPENING-BALANCE",
                description="Opening balance",
                created_at=now,
            )
        )
    session.commit()
    return {"wallets": len(ALL_AGENTS)}


if __name__ == "__main__":
    from wallet_service.main import SessionFactory, engine
    from wallet_service.models import Base

    Base.metadata.create_all(engine)
    with SessionFactory() as s:
        print("wallet seed:", reset(s))

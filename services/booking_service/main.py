"""Booking service: the agent-facing API (auth, search, bookings, wallet view)."""

from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from booking_service import migrations, seed
from booking_service.config import settings
from booking_service.deps import SessionFactory, engine
from booking_service.models import Agent, Base
from booking_service.routers import admin, auth, bookings, search, wallet
from common.clock import test_hooks_enabled
from common.db import startup_lock, wait_for_database
from common.web import create_app


def _startup() -> None:
    wait_for_database(engine)
    with startup_lock(engine, "booking-service-startup"):
        Base.metadata.create_all(engine)
        migrations.apply(engine)
        with SessionFactory() as session:
            if not session.scalar(select(func.count()).select_from(Agent)):
                seed.reset(session)


app = create_app(
    "booking-service",
    "Booking Service",
    "Agent-facing API: login, flight/hotel search, bookings, cancellation and wallet view.",
    startup=_startup,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "Idempotent-Replayed"],
)
app.include_router(auth.router)
app.include_router(search.router)
app.include_router(bookings.router)
app.include_router(wallet.router)
if test_hooks_enabled():
    app.include_router(admin.router)

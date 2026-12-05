"""Process-wide resources (DB engine, outbound clients) and their FastAPI dependencies."""

from collections.abc import Iterator

from fastapi import Depends
from sqlalchemy.orm import Session

from booking_service.clients import SupplierClient, WalletClient
from booking_service.config import settings
from booking_service.logic import BookingService
from booking_service.repository import SqlBookingRepository
from common.db import make_engine, make_session_factory

engine = make_engine(settings.database_url)
SessionFactory = make_session_factory(engine)

supplier_client = SupplierClient(
    settings.supplier_url, settings.supplier_api_key, settings.supplier_timeout
)
wallet_client = WalletClient(settings.wallet_url, settings.internal_token, settings.wallet_timeout)


def get_session() -> Iterator[Session]:
    with SessionFactory() as session:
        yield session


def get_supplier() -> SupplierClient:
    return supplier_client


def get_wallet() -> WalletClient:
    return wallet_client


def get_booking_service(session: Session = Depends(get_session)) -> BookingService:
    return BookingService(SqlBookingRepository(session), supplier_client, wallet_client)

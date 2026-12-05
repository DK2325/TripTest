from datetime import datetime

from fastapi import APIRouter, Depends, Header, Query, Response

from booking_service.auth import current_agent
from booking_service.deps import get_booking_service
from booking_service.logic import BookingService
from booking_service.models import Agent
from booking_service.schemas import (
    BookingCreate,
    BookingOut,
    BookingPage,
    BookingSummary,
    RefundPreview,
)
from common.clock import request_now
from common.errors import APIError

router = APIRouter(prefix="/bookings", tags=["bookings"])

IDEMPOTENCY_HEADER = "Idempotency-Key"


@router.post("", response_model=BookingOut, status_code=201)
def create_booking(
    body: BookingCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias=IDEMPOTENCY_HEADER),
    agent: Agent = Depends(current_agent),
    service: BookingService = Depends(get_booking_service),
    now: datetime = Depends(request_now),
) -> BookingOut:
    if not idempotency_key or not 8 <= len(idempotency_key) <= 80:
        raise APIError(
            400, "IDEMPOTENCY_KEY_REQUIRED", f"{IDEMPOTENCY_HEADER} header (8-80 chars) is required"
        )
    booking, replayed = service.create(agent.id, body, idempotency_key, now)
    if replayed:
        response.status_code = 200
        response.headers["Idempotent-Replayed"] = "true"
    return BookingOut.of(booking)


@router.get("", response_model=BookingPage)
def list_bookings(
    status: str | None = Query(default=None, pattern="^(CONFIRMED|CANCELLED)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    agent: Agent = Depends(current_agent),
    service: BookingService = Depends(get_booking_service),
) -> BookingPage:
    rows, total = service.repo.list_for_agent(agent.id, status, (page - 1) * page_size, page_size)
    return BookingPage(
        items=[BookingSummary.of(b) for b in rows],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=-(-total // page_size),
    )


@router.get("/{booking_id}", response_model=BookingOut)
def get_booking(
    booking_id: str,
    agent: Agent = Depends(current_agent),
    service: BookingService = Depends(get_booking_service),
) -> BookingOut:
    return BookingOut.of(service.get(agent.id, booking_id))


@router.get("/{booking_id}/refund-preview", response_model=RefundPreview)
def refund_preview(
    booking_id: str,
    agent: Agent = Depends(current_agent),
    service: BookingService = Depends(get_booking_service),
    now: datetime = Depends(request_now),
) -> RefundPreview:
    return service.refund_preview(agent.id, booking_id, now)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(
    booking_id: str,
    agent: Agent = Depends(current_agent),
    service: BookingService = Depends(get_booking_service),
    now: datetime = Depends(request_now),
) -> BookingOut:
    return BookingOut.of(service.cancel(agent.id, booking_id, now))

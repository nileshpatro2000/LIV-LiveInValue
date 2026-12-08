from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session, require_roles
from app.api.v1.routes.common import single_response
from app.schemas.booking import RazorpayVerify
from app.security.auth import Principal

router = APIRouter()


@router.post("/payments/razorpay/verify")
async def verify_razorpay_payment(
    payload: RazorpayVerify,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.verify_payment(
        session,
        principal,
        booking_id=payload.booking_id,
        order_id=payload.razorpay_order_id,
        payment_id=payload.razorpay_payment_id,
        signature=payload.razorpay_signature,
        request_id=request.state.request_id,
    )
    return single_response(request, result)


@router.post("/payments/razorpay/webhook")
async def razorpay_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    raw_body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature", "")
    event_id = request.headers.get("X-Razorpay-Event-Id")
    result = await request.app.state.booking_service.handle_webhook(
        session, raw_body, signature, event_id, request.state.request_id
    )
    return single_response(request, result)

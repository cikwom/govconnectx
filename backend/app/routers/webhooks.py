import hashlib
import hmac
import json
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.notification_delivery import NotificationDelivery

router = APIRouter(prefix="/api/v1/webhooks", tags=["Provider webhooks"])

TERMII_DELIVERED = {"delivered"}
TERMII_ACCEPTED = {"message sent"}
TERMII_FAILED = {
    "dnd active on phone number",
    "message failed",
    "rejected",
    "expired",
}


@router.post("/termii/delivery", status_code=202)
async def termii_delivery_report(
    request: Request,
    signature: str | None = Header(default=None, alias="X-Termii-Signature"),
    db: Session = Depends(get_db),
):
    """Verify Termii's HMAC-SHA512 webhook and reconcile an SMS delivery receipt."""
    secret = os.getenv("TERMII_SECRET_KEY")
    if not secret:
        raise HTTPException(status_code=503, detail="Termii webhook verification is not configured")

    raw_body = await request.body()
    if not signature:
        raise HTTPException(status_code=401, detail="Missing Termii signature")
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha512).hexdigest()
    if not hmac.compare_digest(expected, signature.strip().lower()):
        raise HTTPException(status_code=401, detail="Invalid Termii signature")

    try:
        payload = json.loads(raw_body)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid webhook JSON") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid webhook payload")

    message_id = str(payload.get("message_id") or "").strip()
    provider_status = str(payload.get("status") or "").strip()
    if not message_id or not provider_status:
        raise HTTPException(status_code=422, detail="message_id and status are required")

    normalized_status = provider_status.casefold()
    if normalized_status not in TERMII_DELIVERED | TERMII_ACCEPTED | TERMII_FAILED:
        raise HTTPException(status_code=422, detail="Unsupported Termii delivery status")

    delivery = (
        db.query(NotificationDelivery)
        .filter(
            NotificationDelivery.channel == "sms",
            NotificationDelivery.provider_reference == message_id,
        )
        .with_for_update()
        .first()
    )
    if delivery is None:
        return {"received": True, "matched": False}

    now = datetime.now(timezone.utc)
    # A late failure report must never downgrade a confirmed handset delivery.
    if delivery.status == "delivered":
        return {"received": True, "matched": True, "status": "delivered"}

    delivery.provider_status = provider_status[:40]
    delivery.receipt_received_at = delivery.receipt_received_at or now
    if normalized_status in TERMII_DELIVERED:
        delivery.status = "delivered"
        delivery.sent_at = delivery.sent_at or now
        delivery.failure_type = None
        delivery.last_error = None
    elif normalized_status in TERMII_ACCEPTED:
        if delivery.status in ("queued", "sending"):
            delivery.status = "sent"
            delivery.sent_at = delivery.sent_at or now
    else:
        delivery.status = "failed"
        delivery.failure_type = "delivery_receipt"
        delivery.last_error = provider_status[:300]
    delivery.updated_at = now
    db.commit()
    return {"received": True, "matched": True, "status": delivery.status}

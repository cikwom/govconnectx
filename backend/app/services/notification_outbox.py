import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_

from app.database import SessionLocal
from app.models.notification_delivery import NotificationDelivery
from app.models.user import User
from app.models.user_preference import UserPreference
from app.services.delivery_result import DeliveryOutcome
from app.services.email_delivery import send_notification_email
from app.services.sms_delivery import send_sms

logger = logging.getLogger(__name__)
LOCK_TIMEOUT = timedelta(minutes=5)


def enqueue_delivery(db, background_tasks, *, recipient_user_id: int, channel: str, destination: str, message: str, subject: str | None = None) -> NotificationDelivery:
    delivery = NotificationDelivery(
        recipient_user_id=recipient_user_id,
        channel=channel,
        destination=destination,
        subject=subject,
        message=message,
        status="queued",
        attempts=0,
        max_attempts=5,
        next_attempt_at=datetime.now(timezone.utc),
    )
    db.add(delivery)
    db.flush()
    if background_tasks is not None:
        background_tasks.add_task(deliver_notification_delivery, delivery.id)
    return delivery



def delivery_eligibility_error(db, delivery: NotificationDelivery) -> str | None:
    """Prevent queued/replayed messages from bypassing current account and consent settings."""
    user = db.query(User).filter(User.id == delivery.recipient_user_id).first()
    if user is None or not user.is_active or user.role == "deleted":
        return "Recipient account is inactive"
    preference = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()

    if delivery.channel == "email":
        if not user.email or user.email != delivery.destination:
            return "Recipient email address is no longer current"
        if preference is not None and not preference.email_notifications:
            return "Email notifications are disabled"
        return None

    if delivery.channel == "sms":
        if not user.phone_number or user.phone_number != delivery.destination or user.phone_verified_at is None:
            return "SMS destination is no longer verified"
        if (
            preference is None
            or not preference.sms_notifications
            or preference.sms_consent_at is None
            or preference.sms_consent_revoked_at is not None
        ):
            return "SMS consent is not active"
        return None

    return "Unsupported notification delivery channel"


def _normalize_outcome(result) -> DeliveryOutcome:
    # Keep compatibility with existing adapters and tests that return booleans.
    if isinstance(result, DeliveryOutcome):
        return result
    accepted = bool(result)
    return DeliveryOutcome(
        accepted=accepted,
        provider_status="accepted" if accepted else None,
        failure_type=None if accepted else "provider_failure",
        retryable=not accepted,
        error_message=None if accepted else "Provider delivery failed",
    )


def deliver_notification_delivery(delivery_id: int) -> bool:
    """Claim one outbox row, attempt delivery once, and persist its retry state."""
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        delivery = (
            db.query(NotificationDelivery)
            .filter(NotificationDelivery.id == delivery_id)
            .with_for_update()
            .first()
        )
        if delivery is None or delivery.status in ("sent", "delivered", "failed"):
            return False
        locked_at = delivery.locked_at
        if locked_at is not None and locked_at.tzinfo is None:
            locked_at = locked_at.replace(tzinfo=timezone.utc)
        if delivery.status == "sending" and locked_at and now - locked_at < LOCK_TIMEOUT:
            return False
        next_attempt = delivery.next_attempt_at
        if next_attempt.tzinfo is None:
            next_attempt = next_attempt.replace(tzinfo=timezone.utc)
        if delivery.status == "queued" and next_attempt > now:
            return False
        eligibility_error = delivery_eligibility_error(db, delivery)
        if eligibility_error:
            delivery.status = "failed"
            delivery.failure_type = "recipient_ineligible"
            delivery.last_error = eligibility_error
            delivery.locked_at = None
            db.commit()
            return False
        if delivery.attempts >= delivery.max_attempts:
            delivery.status = "failed"
            delivery.failure_type = delivery.failure_type or "max_attempts"
            delivery.last_error = delivery.last_error or "Maximum delivery attempts reached"
            delivery.locked_at = None
            db.commit()
            return False

        delivery.status = "sending"
        delivery.attempts += 1
        delivery.locked_at = now
        delivery.updated_at = now
        channel = delivery.channel
        destination = delivery.destination
        subject = delivery.subject
        message = delivery.message
        attempts = delivery.attempts
        max_attempts = delivery.max_attempts
        db.commit()
    finally:
        db.close()

    try:
        if channel == "email":
            raw_result = send_notification_email(destination, subject or "GovConnect update", message)
        elif channel == "sms":
            raw_result = send_sms(destination, message)
        else:
            logger.error("Unsupported notification delivery channel: %s", channel)
            raw_result = DeliveryOutcome(
                False,
                failure_type="unsupported_channel",
                retryable=False,
                error_message="Unsupported notification delivery channel",
            )
        outcome = _normalize_outcome(raw_result)
    except Exception:
        logger.exception("Unexpected notification delivery failure for outbox id %s", delivery_id)
        outcome = DeliveryOutcome(
            False,
            failure_type="unexpected",
            retryable=True,
            error_message="Unexpected provider delivery error",
        )

    db = SessionLocal()
    try:
        delivery = db.query(NotificationDelivery).filter(NotificationDelivery.id == delivery_id).first()
        if delivery is None:
            return outcome.accepted
        now = datetime.now(timezone.utc)
        delivery.locked_at = None
        delivery.updated_at = now
        delivery.provider_reference = outcome.provider_reference or delivery.provider_reference
        delivery.provider_status = outcome.provider_status or delivery.provider_status
        delivery.failure_type = outcome.failure_type
        if outcome.accepted:
            delivery.status = "sent"
            delivery.sent_at = now
            delivery.last_error = None
        elif not outcome.retryable or attempts >= max_attempts:
            delivery.status = "failed"
            delivery.last_error = outcome.error_message or "Provider delivery failed permanently"
        else:
            delay_seconds = min(30 * (2 ** (attempts - 1)), 3600)
            delivery.status = "queued"
            delivery.next_attempt_at = now + timedelta(seconds=delay_seconds)
            delivery.last_error = outcome.error_message or "Provider delivery failed; retry scheduled"
        db.commit()
        return outcome.accepted
    finally:
        db.close()


def process_due_deliveries(batch_size: int = 25, heartbeat_callback=None) -> int:
    """Retry queued deliveries and reclaim jobs abandoned by a crashed worker."""
    now = datetime.now(timezone.utc)
    stale_before = now - LOCK_TIMEOUT
    db = SessionLocal()
    try:
        rows = (
            db.query(NotificationDelivery.id)
            .filter(
                or_(
                    (NotificationDelivery.status == "queued") & (NotificationDelivery.next_attempt_at <= now),
                    (NotificationDelivery.status == "sending") & (NotificationDelivery.locked_at <= stale_before),
                )
            )
            .order_by(NotificationDelivery.created_at.asc())
            .limit(max(1, min(batch_size, 100)))
            .all()
        )
        ids = [row.id for row in rows]
    finally:
        db.close()

    processed = 0
    for delivery_id in ids:
        if deliver_notification_delivery(delivery_id):
            processed += 1
        if heartbeat_callback is not None:
            heartbeat_callback()
    return processed

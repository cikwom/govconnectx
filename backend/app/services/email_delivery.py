import logging
import os
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.user_preference import UserPreference
from app.services.delivery_result import DeliveryOutcome

logger = logging.getLogger(__name__)


def send_notification_email(to_email: str, subject: str, body: str) -> DeliveryOutcome:
    """Send a notification email and classify failures for safe outbox retry."""
    host = os.getenv("SMTP_HOST")
    sender = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER")
    if not host or not sender:
        logger.info("Email notification skipped because SMTP is not configured")
        return DeliveryOutcome(False, failure_type="configuration", retryable=True, error_message="SMTP is not configured")

    message = EmailMessage()
    message["Subject"] = subject[:180]
    message["From"] = sender
    message["To"] = to_email
    message.set_content(
        f"{body}\n\nOpen GovConnect Nigeria to review the update. "
        "Do not reply with passwords, verification codes or sensitive personal information."
    )

    port = int(os.getenv("SMTP_PORT", "587"))
    username = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    timeout = float(os.getenv("SMTP_TIMEOUT_SECONDS", "10"))
    use_ssl = os.getenv("SMTP_USE_SSL", "false").strip().lower() in ("1", "true", "yes")
    use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() in ("1", "true", "yes")

    try:
        client = smtplib.SMTP_SSL(host, port, timeout=timeout) if use_ssl else smtplib.SMTP(host, port, timeout=timeout)
        with client:
            client.ehlo()
            if use_tls and not use_ssl:
                client.starttls()
                client.ehlo()
            if username and password:
                client.login(username, password)
            refused = client.send_message(message)
        if refused:
            codes = []
            for refusal in refused.values():
                try:
                    codes.append(int(refusal[0]))
                except (TypeError, ValueError, IndexError):
                    continue
            retryable = not codes or any(code < 500 for code in codes)
            return DeliveryOutcome(
                False,
                failure_type="recipient_rejected",
                retryable=retryable,
                error_message="SMTP server refused one or more recipients",
            )
        return DeliveryOutcome(True, provider_status="accepted")
    except smtplib.SMTPAuthenticationError:
        logger.exception("SMTP authentication failed for GovConnectX notification")
        return DeliveryOutcome(False, failure_type="authentication", retryable=False, error_message="SMTP authentication failed")
    except smtplib.SMTPRecipientsRefused as exc:
        codes = []
        for refusal in exc.recipients.values():
            try:
                codes.append(int(refusal[0]))
            except (TypeError, ValueError, IndexError):
                continue
        retryable = not codes or any(code < 500 for code in codes)
        return DeliveryOutcome(
            False,
            failure_type="recipient_rejected",
            retryable=retryable,
            error_message="SMTP server refused the recipient",
        )
    except smtplib.SMTPResponseException as exc:
        logger.warning("SMTP returned response code %s for notification delivery", exc.smtp_code)
        retryable = int(exc.smtp_code) < 500
        return DeliveryOutcome(
            False,
            failure_type="smtp_permanent" if not retryable else "smtp_temporary",
            retryable=retryable,
            error_message=f"SMTP rejected delivery (code {exc.smtp_code})",
        )
    except (OSError, smtplib.SMTPException):
        logger.exception("Could not deliver GovConnectX notification email")
        return DeliveryOutcome(False, failure_type="network", retryable=True, error_message="SMTP connection or delivery failed")


def queue_notification_email(db: Session, background_tasks, recipient_user_id: int, subject: str, body: str) -> None:
    """Queue delivery only when the account has not opted out of email updates."""
    user = db.query(User).filter(User.id == recipient_user_id, User.is_active.is_(True)).first()
    if user is None or not user.email:
        return
    preference = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if preference is not None and not preference.email_notifications:
        return
    background_tasks.add_task(send_notification_email, user.email, subject, body)


def queue_notification_channels(db: Session, background_tasks, recipient_user_id: int, subject: str, body: str) -> None:
    """Persist opted-in channel deliveries before scheduling their first attempt."""
    from app.services.notification_outbox import enqueue_delivery

    user = db.query(User).filter(User.id == recipient_user_id, User.is_active.is_(True)).first()
    if user is None:
        return
    preference = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()

    if user.email and (preference is None or preference.email_notifications):
        enqueue_delivery(
            db,
            background_tasks,
            recipient_user_id=user.id,
            channel="email",
            destination=user.email,
            subject=subject,
            message=body,
        )

    if (
        user.phone_number
        and user.phone_verified_at is not None
        and preference is not None
        and preference.sms_notifications
        and preference.sms_consent_at is not None
        and preference.sms_consent_revoked_at is None
    ):
        enqueue_delivery(
            db,
            background_tasks,
            recipient_user_id=user.id,
            channel="sms",
            destination=user.phone_number,
            message=f"{subject}. Sign in to GovConnect Nigeria to view details.",
        )

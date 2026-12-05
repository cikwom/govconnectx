"""Opt-in live SMTP and Termii acceptance tests.

These tests send real messages only when explicitly enabled and when a
controlled test recipient is configured. They are skipped in normal CI.
"""
import os
import unittest
import uuid


LIVE_ENABLED = os.getenv("GOVCONNECTX_RUN_LIVE_NOTIFICATION_TESTS", "").strip().lower() in {
    "1", "true", "yes"
}
EMAIL_RECIPIENT = os.getenv("GOVCONNECTX_TEST_EMAIL_RECIPIENT", "").strip()
SMS_RECIPIENT = os.getenv("GOVCONNECTX_TEST_SMS_RECIPIENT", "").strip()
SMS_EXPLICITLY_ALLOWED = os.getenv("GOVCONNECTX_ALLOW_LIVE_SMS_TEST", "").strip().lower() in {
    "1", "true", "yes"
}

EMAIL_READY = bool(
    LIVE_ENABLED
    and EMAIL_RECIPIENT
    and os.getenv("SMTP_HOST")
    and (os.getenv("SMTP_FROM") or os.getenv("SMTP_USER"))
)
SMS_READY = bool(
    LIVE_ENABLED
    and SMS_EXPLICITLY_ALLOWED
    and SMS_RECIPIENT
    and os.getenv("TERMII_API_KEY")
    and os.getenv("TERMII_SENDER_ID")
)


@unittest.skipUnless(
    EMAIL_READY,
    "live SMTP test requires opt-in, SMTP configuration and GOVCONNECTX_TEST_EMAIL_RECIPIENT",
)
class LiveSMTPIntegrationTests(unittest.TestCase):
    def test_smtp_relay_accepts_a_controlled_test_message(self):
        from app.services.email_delivery import send_notification_email

        marker = "GCX-SMTP-" + uuid.uuid4().hex[:12]
        outcome = send_notification_email(
            EMAIL_RECIPIENT,
            "GovConnectX controlled SMTP integration test",
            f"This is an operator-triggered integration test. Reference: {marker}",
        )
        self.assertTrue(
            outcome.accepted,
            f"SMTP relay did not accept the controlled test message ({outcome.failure_type or 'unknown failure'})",
        )


@unittest.skipUnless(
    SMS_READY,
    "live Termii test requires opt-in, GOVCONNECTX_ALLOW_LIVE_SMS_TEST=1, Termii configuration and GOVCONNECTX_TEST_SMS_RECIPIENT",
)
class LiveTermiiIntegrationTests(unittest.TestCase):
    def test_termii_accepts_a_controlled_test_sms(self):
        from app.services.sms_delivery import send_sms

        marker = "GCX-SMS-" + uuid.uuid4().hex[:12]
        outcome = send_sms(
            SMS_RECIPIENT,
            f"GovConnectX controlled SMS integration test. Reference: {marker}",
        )
        self.assertTrue(
            outcome.accepted,
            f"Termii did not accept the controlled test SMS ({outcome.failure_type or 'unknown failure'})",
        )
        self.assertTrue(outcome.provider_reference, "Termii acceptance did not include a message reference")


if __name__ == "__main__":
    unittest.main()

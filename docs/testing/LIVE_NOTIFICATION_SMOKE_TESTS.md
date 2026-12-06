# Live email and SMS provider smoke tests

These opt-in tests send real messages through the configured SMTP relay and
Termii account. Normal unit tests and GitHub Actions skip them. Run only with
provider test credentials and recipients that you control or have explicit
permission to use.

## Safety requirements

- Use a dedicated non-production SMTP identity and Termii test/development
  account where available.
- Use a controlled mailbox for email.
- Use a phone number whose owner has explicitly agreed to receive the test SMS.
- Termii may charge for SMS. Do not set the SMS opt-in variable unless you
  intentionally authorize one real test message.
- Never use citizen contact details or production notification outbox rows.
- Keep provider credentials in the shell's secret-injection mechanism; never
  commit them or paste them into chat.
- The tests call the provider adapters directly. They do not enqueue a
  notification, change a citizen's consent, or exercise administrator replay.

## Configure and run

From the `backend` directory, inject the normal SMTP settings
(`SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, optional `SMTP_USER`,
`SMTP_PASSWORD`, and TLS settings) and/or Termii settings
(`TERMII_API_KEY`, `TERMII_SENDER_ID`, optional `TERMII_API_URL`).

PowerShell example for an explicitly controlled email test:

```powershell
$env:GOVCONNECTX_RUN_LIVE_NOTIFICATION_TESTS = "1"
$env:GOVCONNECTX_TEST_EMAIL_RECIPIENT = "your-controlled-test-mailbox@example.test"
python -m unittest discover -s tests -p "test_live_notification_integration.py" -v
```

To additionally authorize one real SMS, set the explicit SMS opt-in and
controlled recipient before running the same command:

```powershell
$env:GOVCONNECTX_ALLOW_LIVE_SMS_TEST = "1"
$env:GOVCONNECTX_TEST_SMS_RECIPIENT = "+2348012345678"
python -m unittest discover -s tests -p "test_live_notification_integration.py" -v
```

The example addresses are placeholders. Replace them only with test
destinations you control. Remove the opt-in and recipient variables after the
run. The test reports whether the provider accepted the message; SMTP
acceptance is not mailbox delivery, and Termii acceptance is not handset
delivery. Verify SMS delivery separately through the signed Termii receipt
webhook and the administrator delivery record.

A skipped test means its explicit opt-in or required configuration was absent;
it is not evidence that the provider is working.

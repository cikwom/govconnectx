# Production API security configuration

GovConnectX applies explicit host/origin validation and baseline browser security headers. Production deployments must set these values before starting the API; development defaults intentionally remain permissive for local Vite/API work.

## Required production environment

- ENVIRONMENT=production
- ALLOWED_HOSTS — comma-separated exact API hostnames, without schemes or paths (for example, api.example.gov.ng).
- CORS_ORIGINS — comma-separated exact HTTPS frontend origins (for example, https://citizens.example.gov.ng,https://admin.example.gov.ng).
- JWT_SECRET — strong random secret of at least 32 characters.
- DATABASE_URL — managed PostgreSQL connection string; SQLite is rejected in production.

The application fails startup if production ALLOWED_HOSTS or CORS_ORIGINS is missing, contains a wildcard, or includes invalid values. CORS origins must use HTTPS and must not include URL paths. Do not use '*' for production host or origin allowlists.

## Response headers and HTTPS

The API adds:
- X-Content-Type-Options: nosniff
- X-Frame-Options: DENY
- Referrer-Policy: strict-origin-when-cross-origin
- Strict-Transport-Security: max-age=31536000; includeSubDomains (production only)

Terminate TLS at the trusted ingress/load balancer and redirect HTTP to HTTPS there. Only enable HSTS after all subdomains covered by the policy are HTTPS-ready. The API does not attempt an HTTPS redirect itself because deployments may terminate TLS at a reverse proxy.

## Authentication rate limits

Login now enforces both:
- 5 failed attempts per email/IP pair in a rolling 15-minute window.
- 20 failed attempts per account across IP addresses in a rolling 15-minute window.
- 20 failed attempts per source IP across accounts in a rolling 15-minute window.

Throttle keys are SHA-256 digests; raw email/IP pairs are not stored in the login-attempt throttle table. Successful login clears the account-wide and email/IP-pair buckets, while the broader source-IP bucket remains until its rolling window expires. Responses use HTTP 429 and Retry-After.

The application does not trust arbitrary X-Forwarded-For headers. If deployed behind a reverse proxy, configure the ASGI server's proxy-header handling and trusted proxy IP list at the infrastructure layer; never trust forwarded headers from arbitrary clients. Ensure the API sees the actual client IP, otherwise all users behind one untrusted proxy may share a rate-limit bucket.

## Deployment acceptance

1. Set exact ALLOWED_HOSTS and CORS_ORIGINS values in the secret/configuration manager.
2. Confirm startup fails when either production allowlist is absent or invalid.
3. Confirm unknown Host headers are rejected and only approved HTTPS browser origins receive CORS permission.
4. Confirm baseline security headers on API responses and HSTS only in production.
5. Test repeated login failures against one account and across multiple accounts from one source IP.
6. Verify the ingress redirects HTTP to HTTPS and presents a valid certificate.
7. Review proxy trust, access logs, auth-event retention and rate-limit behavior under the expected NAT/mobile network profile.

These repository tests validate configuration and application behavior; they do not replace ingress/TLS validation, external penetration testing or production proxy verification.

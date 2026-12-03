# Browser session and access-token security

## Current bearer-token behavior

- Access tokens are stored in browser `sessionStorage`, scoped to the current tab session. They survive reloads in that tab but are not deliberately persisted across browser restarts.
- Existing `govconnectx_access_token` values in `localStorage` are migrated to `sessionStorage` on first access and removed from persistent storage.
- Clearing a session removes both the current session token and any legacy local-storage copy.
- Access tokens require `sub`, `role`, `ver`, `iat`, `exp` and `type` claims. The API checks that the token role and token version still match the current user record.
- `ACCESS_TOKEN_MINUTES` defaults to 30 and is restricted to 5–120 minutes.
- Password reset and the account's “Sign out all devices” action increment `token_version`, invalidating previously issued tokens.

## Important limitation

`sessionStorage` reduces persistence after a tab/browser session ends, but it is still accessible to JavaScript running in the page. It is **not equivalent to an HttpOnly cookie** and does not make an XSS vulnerability harmless.

A future cookie-based session architecture would need a deliberate same-site/CORS design, Secure/HttpOnly/SameSite cookie settings, CSRF protection, login/logout cookie handling, and compatibility testing for the API and WebSocket flows. Do not add cookies without implementing those controls together.

## Acceptance coverage

Playwright verifies:
- legacy local-storage token migration and removal;
- tokens are not shared through local storage with a newly opened tab;
- new sign-ins store the access token in session storage only.

Backend tests verify required JWT claims and the bounded access-token lifetime. These checks reduce exposure but do not replace external security testing or a full session architecture review.

# Security test report

**Follow-up:** BUG-001 and BUG-002 were fixed and passed the targeted browser regression in `evidence/auth-fix.xml`. The descriptions below document their original reproduction. The latest browser role-handoff test additionally checked selected warehouse/sales denials and cross-company access; it is not an exhaustive security assessment.

The application uses Django session administration and JWT API authentication; CSRF is implemented for cookie-based authentication operations. CSRF was not skipped. Existing automated tests cover selected CSRF, logout, authentication, company isolation, branch restrictions, permission denials, private documents, password invalidation and competing requests. These tests passed in `evidence/project-tests.xml`.

## BUG-001: shared authentication throttle prevents logout

Status: open; severity: Medium; priority: P2. In an isolated browser session, after repeated CSRF requests reached the configured shared `auth` throttle (30/minute), a signed-in user's CSRF request and subsequent logout returned HTTP 429. The UI displayed “Could not sign out. Check your connection and retry.” and remained signed in. `evidence/auth-throttle-confirmation.xml` records the successful reproduction; `evidence/auth-throttle-signout.png` shows the error and signed-in workspace. The screenshot contains no password or token.

Root cause supported by source inspection: `PublicAuth` applies the same `auth` throttle scope to CSRF, login, refresh and logout; the client requests a CSRF token before logout. See `backend/apps/accounts/views.py` (`PublicAuth`, `Csrf`, `Logout`), `backend/config/settings.py` (`auth`: 30/min), and `frontend/src/app/core/api.ts` (`auth`, `logout`). The browser is left in the signed-in state until sign-out succeeds; the reproduction does not establish compromise or cross-user access. The API request rate was deliberately elevated for a controlled local test.

Recommendation: evaluate separate, appropriately protected rate-limit scopes or a safe logout flow that permits reliable session revocation under login/CSRF throttling. Preserve CSRF and abuse defenses. Add regression coverage for independent client sessions sharing an address, rate-limited CSRF, logout/revocation, and refresh/login throttling; recheck anonymous and cross-company access. No application change was made.

## BUG-002: sign-out error appears below the initial viewport

Status: open; severity: Medium; priority: P2. During the same reproduction at 1440 × 900, the sign-out error existed in the DOM but its bounding rectangle was below the initial viewport, so the signed-in screen showed no visible feedback until the page was scrolled. Compare `evidence/auth-error-offscreen.png` with `evidence/auth-throttle-signout.png`; the username is masked. The standalone reproduction asserts the off-screen position. `frontend/src/app/app.html` renders the workspace-level error after the workspace, which has a full-height shell. Recommend placing the error in a visible, accessible location and testing keyboard focus, scrolling, desktop and mobile widths. This is a separate presentation defect; its trigger in this run was BUG-001.

Not tested exhaustively: SQL injection, XSS, mass assignment, malicious uploads, all endpoints/roles, brute-force resistance, session expiry, security headers in deployment and penetration testing. No claim of complete security assurance is made. `DEBUG=True` is part of the local development setup; production suitability was not verified.

# Edge Layer & Hosting Infrastructure Requirements (Documentation Only)

Per `docs/architecture/reference-design.md`, **WAF, network/HTTP rate limiting, and TLS/API gateway termination are infrastructure concerns** provided by the hosting platform and are intentionally not implemented as infrastructure code inside this application repository.

## 1. What the Hosting Platform Must Provide

1. **TLS Termination & Ingress Security:**
   - TLS 1.3 (minimum TLS 1.2) at the edge load balancer / API gateway with automated certificate management and HSTS (`Strict-Transport-Security`).
   - Reject unencrypted plain-HTTP traffic in staging/production.
2. **Web Application Firewall (WAF):**
   - OWASP Core Rule Set (CRS) / managed WAF rules protecting against SQLi, XSS, path traversal, oversized bodies, and automated credential stuffing on `/api/v1/auth/login`.
   - Geo/IP allowlisting or dedicated VPN/zero-trust tunnel for `apps/staff` (`staff` surface).
3. **Edge Rate Limiting (`429 Too Many Requests`):**
   - Per-IP and per-authenticated-identity sliding-window limits (e.g., stricter burst limits on `/api/v1/auth/login`, `/api/v1/chat`, and `/api/v1/transfers`, returning standard `Retry-After` headers).
   - Request body size limits at the reverse proxy (e.g., <= 10 MB for policy/document uploads, <= 64 KB for JSON API routes).
4. **API Gateway Authentication & Surface Routing:**
   - Separate ingress hostnames/routes for the customer surface (`apps/customer`) and staff surface (`apps/staff`).
   - Keycloak / OIDC IdP integration (`KEYCLOAK_JWKS_URL` required in `staging` and `production` per `app/core/config.py`).

## 2. App-Level Controls Already in Place

While edge WAF and HTTP IP rate limiting live in infrastructure (no HTTP `429` limiter middleware is in `backend/app/`), the application enforces complementary defense-in-depth limits:

- **Input & Query Bounds:**
  - `BankingChatRequest.message` (`backend/app/api/v1/endpoints/chat.py`) and `PromptGuard.MAX_MESSAGE_LENGTH = 4000` (`backend/app/services/ai/prompt_guard.py`).
  - Customer search query `q` capped at `max_length=100` (`endpoints/customers.py`); paginated transaction queries capped at `page_size <= 100` (`endpoints/transactions.py`).
- **Agent Token & Loop Budgets (`backend/app/services/ai/budget.py`, `app/core/config.py`):**
  - `AGENT_MAX_TOKENS_PER_REQUEST = 2000`
  - `AGENT_MAX_TOKENS_PER_SESSION = 10000`
  - `AGENT_MAX_IDENTICAL_TOOL_CALLS = 3`
- **Authentication, Surface & Session Limits (`backend/app/core/auth.py`, `app/core/config.py`):**
  - `ACCESS_TOKEN_EXPIRE_MINUTES = 60`, `STAFF_IDLE_TIMEOUT_MINUTES = 10`.
  - `require_surface(...)` and default-deny `require_roles(...)` enforced on all protected routes (verified by `test_every_api_route_declares_surface_and_roles`).
- **Security Response Headers (`backend/app/main.py`, `app/core/middleware.py`):**
  - `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, plus strict `BACKEND_CORS_ORIGINS` allowlist.

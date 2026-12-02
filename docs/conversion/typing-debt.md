# Typing Debt (Out-of-Scope Pre-Existing Modules)

Recorded during Gate A / Gate 5 (`mypy --strict --explicit-package-bases`) on `banking/agent-design-review-2026-12-01` and `reland/agent-design-2026-12-02`.

- **Three new/updated agent packages (`backend/app/services/privacy`, `backend/app/services/ai`, `backend/app/services/tools/domains`):**
  - Local `mypy --strict --explicit-package-bases --follow-imports=silent`: `VERIFIED` — `Success: no issues found in 20 source files` (0 errors).
  - CI run in `.github/workflows/ci-security-and-tests.yml`: configured to run the same strict check; CI execution is currently `NOT VERIFIED` (`BLOCKED`: GitHub Actions disabled on account `AbubakrDA`).

- **Pre-existing typing debt (outside the three new packages): `NOT VERIFIED`**

When mypy follows imports into pre-existing baseline modules outside these three packages, the following 7 out-of-scope errors appear and remain `NOT VERIFIED` / untouched:

| File | Line | Code | Message |
|---|---|---|---|
| `backend/app/core/security.py` | 115 | `no-any-return` | `Returning Any from function declared to return "dict[str, Any] \| None"` |
| `backend/app/core/database.py` | 20 | `dict-item` | `Dict entry 0 has incompatible type "str": "int"; expected "str": "bool"` |
| `backend/app/core/database.py` | 21 | `dict-item` | `Dict entry 1 has incompatible type "str": "int"; expected "str": "bool"` |
| `backend/app/models/conversation.py` | 38 | `name-defined` | `Name "Customer" is not defined; did you mean "customer"?` |
| `backend/app/models/user.py` | 20 | `name-defined` | `Name "Tenant" is not defined; did you mean "tenant"?` |
| `backend/app/models/tenant.py` | 28 | `name-defined` | `Name "User" is not defined` |
| `backend/app/models/customer.py` | 19 | `name-defined` | `Name "Conversation" is not defined; did you mean "conversations"?` |

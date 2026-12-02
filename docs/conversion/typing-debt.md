# Typing Debt (Out-of-Scope Pre-Existing Modules)

Recorded during Gate A (`mypy --strict --explicit-package-bases`) on `banking/agent-design-review-2026-12-01`.

The three new/updated agent packages (`backend/app/services/privacy`, `backend/app/services/ai`, and `backend/app/services/tools/domains`) have **0 errors** under `mypy --strict --explicit-package-bases` (verified with `--follow-imports=silent`: `Success: no issues found in 20 source files`).

When mypy follows imports into pre-existing baseline modules outside these packages, the following 7 out-of-scope errors appear and are left untouched by Gate A:

| File | Line | Code | Message |
|---|---|---|---|
| `backend/app/core/security.py` | 115 | `no-any-return` | `Returning Any from function declared to return "dict[str, Any] \| None"` |
| `backend/app/core/database.py` | 20 | `dict-item` | `Dict entry 0 has incompatible type "str": "int"; expected "str": "bool"` |
| `backend/app/core/database.py` | 21 | `dict-item` | `Dict entry 1 has incompatible type "str": "int"; expected "str": "bool"` |
| `backend/app/models/conversation.py` | 38 | `name-defined` | `Name "Customer" is not defined; did you mean "customer"?` |
| `backend/app/models/user.py` | 20 | `name-defined` | `Name "Tenant" is not defined; did you mean "tenant"?` |
| `backend/app/models/tenant.py` | 28 | `name-defined` | `Name "User" is not defined` |
| `backend/app/models/customer.py` | 19 | `name-defined` | `Name "Conversation" is not defined; did you mean "conversations"?` |

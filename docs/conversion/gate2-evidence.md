# Gate 2 Verification Evidence — Logs and Tracking Screen

Branch: `feature/admin-log-tracking-2026-12-02`

## 1. Backend Verification Output

### Ruff (`cd backend && python -m ruff check app --statistics`)
```text
RUFF_EXIT=0
(0 errors)
```

### Mypy Strict (`cd backend && python -m mypy --strict --explicit-package-bases --follow-imports=silent app/api/v1/endpoints/admin.py app/services/infrastructure/admin_logs.py`)
```text
Success: no issues found in 2 source files
MYPY_EXIT=0
```

### Pytest (`cd backend && python -m pytest -q -rs`)
```text
........................................................................ [ 75%]
...................s....                                                 [100%]
=========================== short test summary info ===========================
SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)
95 passed, 1 skipped in 3.29s
```

---

## 2. Frontend Verification Output (`npm run typecheck && npm test && npm run build`)

### Typecheck (`npm run typecheck`)
```text
> @banking/customer-app@0.1.0 typecheck
> tsc --noEmit

> @banking/staff-app@0.1.0 typecheck
> tsc --noEmit
```
Exit code: `0`.

### Tests (`npm test`)
```text
> @banking/customer-app@0.1.0 test
> vitest run

 ✓ src/tests/CustomerApp.test.tsx (3 tests) 404ms

 Test Files  1 passed (1)
      Tests  3 passed (3)

> @banking/staff-app@0.1.0 test
> vitest run

 ✓ src/tests/StaffApp.test.tsx (5 tests) 638ms
   ✓ Staff Operations App > never calls GET /api/v1/audit and renders all four redacted admin tabs plus broken-chain alert and Arabic RTL 338ms

 Test Files  1 passed (1)
      Tests  5 passed (5)
```
(`StaffApp.test.tsx` explicitly asserts `GET /api/v1/audit` is never called and `risk_officer` sees only `Audit log` and `Transfers`.)

### Build (`npm run build`)
```text
> @banking/customer-app@0.1.0 build
> tsc && vite build
✓ 31 modules transformed.
dist/index.html                  0.34 kB │ gzip:  0.25 kB
dist/assets/index-Df6f9wSG.js  159.11 kB │ gzip: 51.81 kB
✓ built in 1.05s

> @banking/staff-app@0.1.0 build
> tsc && vite build
✓ 32 modules transformed.
dist/index.html                  0.35 kB │ gzip:  0.25 kB
dist/assets/index-BEmabFji.js  175.02 kB │ gzip: 54.53 kB
✓ built in 1.16s
```

---

## 3. Gate 2 Screenshots & Role Verification (`docs/conversion/screens/`)

- **`docs/conversion/screens/gate2-admin-en.png`** — Admin (`admin@conversabank.example.com`) in English: displays `"Logs and tracking"`, `"Read-only diagnostic view"`, `"Showing masked data"`, red audit chain broken banner (`Audit hash chain: Broken | Checked entries: 47 | Broken at ID: e3725955-8601-4d2f-8695-89cb8a0eb2c7 | Last verified: 2026-12-03T04:31:41.267Z`), all 4 tabs (`Audit log`, `Transfers`, `Agent activity`, `Limit changes`), filters, masked log table, and pagination.
- **`docs/conversion/screens/gate2-admin-ar.png`** — Admin (`admin@conversabank.example.com`) in Arabic RTL (`dir="rtl"`): displays `"السجلات والتتبع"`, `"عرض تشخيصي للقراءة فقط"`, `"عرض البيانات المقنّعة"`, red Arabic audit chain banner, and all 4 Arabic tabs (`سجل التدقيق`, `التحويلات`, `نشاط الوكيل`, `تغييرات الحدود`).
- **`docs/conversion/screens/gate2-risk-en.png`** — Risk Officer (`risk@conversabank.example.com`) in English: displays `"Logs and tracking"`, `"Showing masked data"`, audit chain banner, and ONLY 2 tabs (`Audit log` and `Transfers`; `Agent activity` and `Limit changes` are hidden and blocked on server with `403`).
- **`docs/conversion/screens/gate2-risk-ar.png`** — Risk Officer (`risk@conversabank.example.com`) in Arabic RTL (`dir="rtl"`): displays ONLY the 2 Arabic tabs (`سجل التدقيق` and `التحويلات`).
- **`docs/conversion/screens/gate2-customer-en.png`** — Customer (`customer@conversabank.example.com`) in English on Customer Portal (`http://localhost:3000/`): shows only customer banking sections (`Accounts & Balances`, `Recent Transactions`, `New Transfer`, `Card Controls`, `How is this deployed?`, `Bilingual AI Assistant`); no admin menu or logs section.
- **`docs/conversion/screens/gate2-customer-ar.png`** — Customer (`customer@conversabank.example.com`) in Arabic RTL (`dir="rtl"`) on Customer Portal: shows only Arabic customer banking sections; no admin menu or logs section.
- **`docs/conversion/screens/gate2-customer-staff-refused-ar.png`** — Customer credentials rejected on Staff Portal (`http://localhost:3001/`) with alert `"Staff portal refuses customer credentials."` (and server returns `403` on all `/api/v1/admin/*` endpoints).

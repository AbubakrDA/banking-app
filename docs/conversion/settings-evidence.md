# Admin Settings Console — Phase 1 Verification Evidence

Branch: `feature/admin-settings-2026-12-03` (based on `security/log-access-2026-12-03` @ `3aa83db`)

## Phase 1 Summary
- **Backend models & migration**:
  - `backend/app/models/admin_settings.py`: `AdminSetting`, `AdminSettingChange`, and `SETTINGS_SECTIONS` (`users`, `database`, `deployment`, `backup`, `logs`, `chat_history`, `reports`).
  - `backend/alembic/versions/021_admin_settings_and_maker_checker.py`: SQLite/PostgreSQL migration creating `admin_settings` and `admin_setting_changes` with PostgreSQL RLS policies.
- **Backend service & endpoints**:
  - `backend/app/services/infrastructure/admin_settings.py` (`AdminSettingsService`): maker-checker change requests recording old value, new value, requester, approver, decision timestamps; reuses `OrganizationSettings.deployment_mode` for `deployment` (`native` / `docker` local options and `cloud` stub returning `"Cloud deployment is not configured yet."`). Refuses self-approval/self-rejection (`403 SELF_APPROVAL_FORBIDDEN`) and audits every view, request, denial, approval, and rejection.
  - `backend/app/api/v1/endpoints/admin_settings.py`: Mounted at `/api/v1/admin/settings` (`require_surface("staff")` + `require_roles("admin")`), reusing `enforce_logs_stepup` (`X-Logs-Stepup-Token` / `X-MFA-Code`) on all mutating endpoints.
- **Staff UI & shared package**:
  - `packages/shared/src/adminSettingsClient.ts`, `types.ts`, `translations.ts`, `index.ts`
  - `apps/staff/src/components/AdminSettingsConsole.tsx`, wired in `apps/staff/src/App.tsx` for `role === 'admin'` only.

## Tool Verification Outputs (Phase 1)

### 1. Backend Ruff
Command:
```powershell
cd backend && python -m ruff check app tests/test_admin_settings_phase1.py --statistics
```
Output:
```text
RUFF_EXIT=0
```

### 2. Backend Mypy Strict
Command:
```powershell
cd backend && python -m mypy --strict --explicit-package-bases --follow-imports=silent app/models/admin_settings.py app/services/infrastructure/admin_settings.py app/api/v1/endpoints/admin_settings.py app/services/infrastructure/admin_logs.py
```
Output:
```text
Success: no issues found in 4 source files
MYPY_EXIT=0
```

### 3. Backend Pytest
Command:
```powershell
cd backend && python -m pytest -q -rs
```
Output:
```text
........................................................................ [ 69%]
..........................s....                                          [100%]
=========================== short test summary info ===========================
SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)
102 passed, 1 skipped in 4.22s
```

Targeted Phase 1 suite (`test_admin_settings_phase1.py`, `test_tenant_and_route_audit.py`, `test_deployment_mode.py`):
```text
tests/test_admin_settings_phase1.py::test_settings_endpoints_reject_all_non_admin_roles_and_require_stepup PASSED [ 16%]
tests/test_admin_settings_phase1.py::test_settings_maker_checker_deployment_mode_self_approval_refused_and_audited PASSED [ 33%]
tests/test_tenant_and_route_audit.py::test_tenants_current_requires_auth_and_loads_from_db PASSED [ 50%]
tests/test_tenant_and_route_audit.py::test_every_api_route_declares_surface_and_roles PASSED [ 66%]
tests/test_deployment_mode.py::test_deployment_mode_default_valid_invalid_rbac_and_audit PASSED [ 83%]
tests/test_deployment_mode.py::test_cloud_deploy_stub_raises_not_configured PASSED [100%]

============================== 6 passed in 0.96s ==============================
```

### 4. Alembic Migration (SQLite)
Command:
```powershell
cd backend && python -m alembic upgrade head
```
Output:
```text
INFO  [alembic.runtime.migration] Running upgrade 020_add_missing_is_active_columns -> 021_admin_settings_and_maker_checker, Add admin_settings and admin_setting_changes tables with PostgreSQL RLS.
ALEMBIC_EXIT=0
```

### 5. Frontend Typecheck, Tests & Build
Command:
```powershell
npm run typecheck && npm test && npm run build
```
Output:
```text
TYPECHECK_EXIT=0
Customer App Vitest: Test Files 1 passed (1), Tests 3 passed (3)
Staff App Vitest:    Test Files 1 passed (1), Tests 6 passed (6)
TEST_EXIT=0
Customer App build:  dist/assets/index-C8kHIFK8.js  162.27 kB (built in 1.06s)
Staff App build:     dist/assets/index-DmBbjdm2.js  190.24 kB (built in 1.05s)
BUILD_EXIT=0
```

## Screenshots (Phase 1)
- English (Admin): `docs/conversion/screens/settings-phase1-admin-en.png`
- Arabic RTL (Admin): `docs/conversion/screens/settings-phase1-admin-ar.png`
- Risk Officer UI check: Confirmed via browser subagent on `http://localhost:3001` that `Admin Settings Console` (`admin-settings-console`) is absent for `risk_officer`.

## Open Decisions for Owner
1. **Backup targets**: Confirm configured named storage locations / mount paths and S3 bucket policy before Phase 4/5 execution.
2. **Retention**: Confirm default retention period (currently 90 days per `docs/decisions.md`, configurable in admin settings) across backups, logs, and chat metadata.
3. **Unmasked fields**: Confirm which PII fields (if any) may ever be unmasked under emergency dual-control + stated reason (currently reports/logs remain strictly masked; chat text requires separate step-up + logged reason in Phase 6).

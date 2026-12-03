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

---

## Phase 2 Summary (Users)
- **Database & Auth**:
  - Added `User.last_login_at` in `backend/app/models/user.py` and `AdminUserChangeRequest` in `backend/app/models/admin_settings.py`, backed by Alembic migration `022_user_last_login_and_admin_user_changes.py` (with PostgreSQL RLS).
  - Updated `POST /api/v1/auth/login` (`backend/app/api/v1/endpoints/auth.py`) to block disabled accounts (`is_active=False` -> `403 "User account is disabled"`) and update `user.last_login_at` on successful login.
  - Updated `mask_email` (`backend/app/services/banking/service.py`) so short local parts (`len(local) < 4`) reveal only 1 char before `***@domain`.
- **Service & API**:
  - `backend/app/services/infrastructure/admin_settings_users.py` (`AdminSettingsUsersService`) and routes in `backend/app/api/v1/endpoints/admin_settings.py`:
    - `GET /api/v1/admin/settings/users` (masked email, role, status, `last_login_at`, audited `ADMIN_SETTINGS_USERS_VIEW`).
    - `GET /api/v1/admin/settings/users/changes`, `POST /api/v1/admin/settings/users/changes`, `POST .../approve`, `POST .../reject` (all `admin`-only, step-up protected on mutations, dual-control maker-checker blocking self-approval/self-rejection with `403 SELF_APPROVAL_FORBIDDEN`, and fully audited).
- **Staff UI**:
  - `apps/staff/src/components/AdminSettingsUsersSection.tsx`, `packages/shared/src/adminSettingsClient.ts`, `types.ts`, `translations.ts`, and Vitest test in `apps/staff/src/tests/StaffApp.test.tsx`.

## Tool Verification Outputs (Phase 2)

### 1. Backend Ruff
Command:
```powershell
cd backend && python -m ruff check app tests/test_admin_settings_phase1.py tests/test_admin_settings_phase2_users.py --statistics
```
Output:
```text
RUFF_EXIT=0
```

### 2. Backend Mypy Strict
Command:
```powershell
cd backend && python -m mypy --strict --explicit-package-bases --follow-imports=silent app/models/user.py app/models/admin_settings.py app/services/infrastructure/admin_settings_users.py app/api/v1/endpoints/admin_settings.py app/api/v1/endpoints/auth.py
```
Output:
```text
Success: no issues found in 5 source files
MYPY_EXIT=0
```

### 3. Backend Pytest
Targeted Phase 2 + Auth suite (`tests/test_admin_settings_phase2_users.py`, `tests/test_auth_security.py`):
```text
tests/test_admin_settings_phase2_users.py::test_settings_users_rbac_and_stepup PASSED [ 11%]
tests/test_admin_settings_phase2_users.py::test_users_masked_list_role_change_disable_login_block_and_audit PASSED [ 22%]
tests/test_auth_security.py::test_login_success PASSED                   [ 33%]
tests/test_auth_security.py::test_unauthenticated_request_rejected PASSED [ 44%]
tests/test_auth_security.py::test_tampered_token_rejected PASSED         [ 55%]
tests/test_auth_security.py::test_expired_token_rejected PASSED          [ 66%]
tests/test_auth_security.py::test_rbac_admin_vs_agent_permissions PASSED [ 77%]
tests/test_auth_security.py::test_strict_multi_tenant_isolation PASSED   [ 88%]
tests/test_auth_security.py::test_jwt_validation_edge_cases PASSED       [100%]

============================== 9 passed in 1.90s ==============================
```

Full suite run:
```text
SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)
104 passed, 1 skipped in 5.77s
```

### 4. Alembic Migration (SQLite)
```text
INFO  [alembic.runtime.migration] Running upgrade 021_admin_settings_and_maker_checker -> 022_user_last_login_and_admin_user_changes, Add users.last_login_at and admin_user_change_requests table with PostgreSQL RLS.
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
Staff App Vitest:    Test Files 1 passed (1), Tests 7 passed (7)
TEST_EXIT=0
Customer App build:  dist/assets/index-9pO1ZCOP.js  163.14 kB (built in 1.03s)
Staff App build:     dist/assets/index-Bj03VdR-.js  198.34 kB (built in 1.11s)
BUILD_EXIT=0
```

## Screenshots (Phase 2)
- English (Users Section): `docs/conversion/screens/settings-phase2-users-en.png`
- Arabic RTL (Users Section): `docs/conversion/screens/settings-phase2-users-ar.png`

---

## Phase 3 Summary (Masked Reports)
- **Model & Migration**:
  - Added `AdminGeneratedReport` (`admin_generated_reports`) in `backend/app/models/admin_settings.py` recording `report_type`, `export_format`, `generated_by_user_id`, `generated_by_role`, `filters_json`, `row_count`, and `generated_at`, with Alembic migration `023_admin_generated_reports.py` (PostgreSQL RLS + SQLite compatible).
- **Service & API**:
  - `backend/app/services/infrastructure/admin_settings_reports.py` (`AdminSettingsReportsService`): server-side masked report generation for `users`, `transactions`, `chat_history` (metadata counts/dates only, no message text), and `logs`, with CSV export (RFC-4180 + formula injection guard) and ReportLab PDF export.
  - Endpoints in `backend/app/api/v1/endpoints/admin_settings.py`: `GET /api/v1/admin/settings/reports/history`, `POST /api/v1/admin/settings/reports/generate`, and `GET /api/v1/admin/settings/reports/export` (`admin`-only, step-up protected on generate/export, audited via `ADMIN_SETTINGS_REPORT_GENERATED` and `ADMIN_SETTINGS_REPORTS_HISTORY_VIEW`).
- **Staff UI**:
  - `apps/staff/src/components/AdminSettingsReportsSection.tsx`, `packages/shared/src/adminSettingsClient.ts`, `types.ts`, `translations.ts`, and Vitest test in `apps/staff/src/tests/StaffApp.test.tsx`.

## Tool Verification Outputs (Phase 3)

### 1. Backend Ruff
Command:
```powershell
cd backend && python -m ruff check app tests/test_admin_settings_phase3_reports.py --statistics
```
Output:
```text
RUFF_EXIT=0
```

### 2. Backend Mypy Strict
Command:
```powershell
cd backend && python -m mypy --strict --explicit-package-bases --follow-imports=silent app/models/admin_settings.py app/services/infrastructure/admin_settings_reports.py app/api/v1/endpoints/admin_settings.py
```
Output:
```text
Success: no issues found in 3 source files
MYPY_EXIT=0
```

### 3. Backend Pytest
Targeted Phase 3 (`tests/test_admin_settings_phase3_reports.py`):
```text
tests/test_admin_settings_phase3_reports.py::test_reports_rbac_and_stepup_required PASSED [ 50%]
tests/test_admin_settings_phase3_reports.py::test_all_four_masked_reports_csv_and_pdf_exclude_pii_and_audit PASSED [100%]

============================== 2 passed, 1 warning in 1.17s ===================
```

Full suite run:
```text
SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)
106 passed, 1 skipped, 1 warning in 5.89s
```

### 4. Alembic Migration (SQLite)
```text
INFO  [alembic.runtime.migration] Running upgrade 022_user_last_login_and_admin_user_changes -> 023_admin_generated_reports, Add admin_generated_reports table with PostgreSQL RLS.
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
Staff App Vitest:    Test Files 1 passed (1), Tests 8 passed (8)
TEST_EXIT=0
Customer App build:  dist/assets/index-CHBun06V.js  164.45 kB (built in 1.35s)
Staff App build:     dist/assets/index-CmzrF_kr.js  208.11 kB (built in 1.02s)
BUILD_EXIT=0
```

## Screenshots (Phase 3)
- English (Reports Section): `docs/conversion/screens/settings-phase3-reports-en.png`
- Arabic RTL (Reports Section): `docs/conversion/screens/settings-phase3-reports-ar.png`

---

## Phase 4 Summary (Backup and Restore)
- **Configuration & Service**:
  - Added configured named `BACKUP_TARGETS` (`local_primary`, `local_archive`) in `backend/app/core/config.py`.
  - Added `AdminSettingsBackupService` in `backend/app/services/infrastructure/admin_settings_backup.py`:
    - Refuses unencrypted backups (`encrypt=False` -> `400`, audited `ADMIN_SETTINGS_UNENCRYPTED_BACKUP_REFUSED`) and non-configured targets (`400`).
    - Serializes tenant DB snapshot across 18 tables in FK dependency order, compresses and encrypts at rest with Fernet (`get_log_encryption_key()`), writes atomically inside configured allow-listed directory.
    - Executes mandatory temporary SQLite DB restore (`_verify_restore_in_temp_db`) with `PRAGMA foreign_keys=ON`, decrypts, verifies SHA-256 checksum, inserts and queries back every table row count.
    - Marks `BackupRecord.status = "COMPLETED"` ONLY if the restore test passes (`RestoreDrill.status = "SUCCESS"`); any failure marks BOTH `BackupRecord.status = "FAILED"` and `RestoreDrill.status = "FAILED"`. Records both backup & restore events in `AuditLog`.
- **API & UI**:
  - Endpoints in `backend/app/api/v1/endpoints/admin_settings.py`: `GET /api/v1/admin/settings/backup/targets`, `GET /api/v1/admin/settings/backup/history`, and `POST /api/v1/admin/settings/backup/run` (`admin`-only, step-up MFA required on run).
  - UI in `apps/staff/src/components/AdminSettingsBackupSection.tsx`, shared client & types (`adminSettingsClient.ts`, `types.ts`, `translations.ts`), and Vitest coverage in `apps/staff/src/tests/StaffApp.test.tsx`.

## Tool Verification Outputs (Phase 4)

### 1. Backend Ruff
Command:
```powershell
cd backend && python -m ruff check app tests/test_admin_settings_phase4_backup.py --statistics
```
Output:
```text
RUFF_EXIT=0
```

### 2. Backend Mypy Strict
Command:
```powershell
cd backend && python -m mypy --strict --explicit-package-bases --follow-imports=silent app/services/infrastructure/admin_settings_backup.py app/api/v1/endpoints/admin_settings.py
```
Output:
```text
Success: no issues found in 2 source files
MYPY_EXIT=0
```

### 3. Backend Pytest & Restore Test Result
Targeted Phase 4 (`tests/test_admin_settings_phase4_backup.py`):
```text
tests/test_admin_settings_phase4_backup.py::test_backup_rbac_stepup_target_allowlist_and_unencrypted_refused PASSED [ 50%]
tests/test_admin_settings_phase4_backup.py::test_encrypted_backup_runs_real_temp_restore_and_marks_failed_when_restore_fails PASSED [100%]

============================== 2 passed, 1 warning in 1.88s ===================
```

Full suite run:
```text
SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)
108 passed, 1 skipped, 1 warning in 8.10s
```

Live UI restore verification on `http://localhost:3001`:
- Executed encrypted backup against `local_primary` -> `status: COMPLETED`, `restore_status: SUCCESS`, `18 tables / 179 rows` restored and verified in temporary SQLite DB (`sha256: b31317a4b749...`).

### 4. Frontend Typecheck, Tests & Build
Command:
```powershell
npm run typecheck && npm test && npm run build
```
Output:
```text
TYPECHECK_EXIT=0
Customer App Vitest: Test Files 1 passed (1), Tests 3 passed (3)
Staff App Vitest:    Test Files 1 passed (1), Tests 9 passed (9)
TEST_EXIT=0
Customer App build:  dist/assets/index-D-tpkz8w.js  165.71 kB (built in 1.22s)
Staff App build:     dist/assets/index-COkxxqjd.js  213.89 kB (built in 1.26s)
BUILD_EXIT=0
```

## Screenshots (Phase 4)
- English (Backup & Restore Section): `docs/conversion/screens/settings-phase4-backup-en.png`
- Arabic RTL (Backup & Restore Section): `docs/conversion/screens/settings-phase4-backup-ar.png`

---

## Phase 5 Summary (Copy Database, Copy Logs)
- **Configuration, Runbook & Model**:
  - Added named target allow-lists `DATABASE_COPY_TARGETS` and `LOG_COPY_TARGETS` in `backend/app/core/config.py`.
  - Documented the backup-then-restore move procedure in `docs/RUNBOOK.md`.
  - Added `AdminDataCopyRecord` (`admin_data_copy_records`) in `backend/app/models/admin_settings.py` and Alembic migration `024_admin_data_copy_records.py` (with PostgreSQL RLS).
- **Service & API**:
  - Added `AdminSettingsCopyService` in `backend/app/services/infrastructure/admin_settings_copy.py`:
    - Strictly enforces named allow-listed targets (`DATABASE_COPY_TARGETS`, `LOG_COPY_TARGETS`) and rejects free-typed paths or path traversal (`400`, audited `ADMIN_SETTINGS_COPY_TARGET_DENIED`).
    - Refuses live database/log moves (`409 CONFLICT` referencing `docs/RUNBOOK.md`, audited `ADMIN_SETTINGS_LIVE_DB_MOVE_REFUSED` / `ADMIN_SETTINGS_LOG_MOVE_REFUSED`).
    - Encrypts DB snapshot copies and PII-redacted log copies at rest with `Fernet(get_log_encryption_key())` and records `ADMIN_SETTINGS_DATABASE_COPIED` / `ADMIN_SETTINGS_LOGS_COPIED`.
  - Endpoints in `backend/app/api/v1/endpoints/admin_settings.py`: `GET /api/v1/admin/settings/copy/targets`, `GET /api/v1/admin/settings/copy/history`, and `POST /api/v1/admin/settings/copy/execute` (`admin`-only, step-up MFA required on execute).
- **Staff UI**:
  - `apps/staff/src/components/AdminSettingsCopySection.tsx` mounted in `Database` and `Logs` tabs of `AdminSettingsConsole.tsx`, with EN/AR RTL labels (`adminSettingsClient.ts`, `types.ts`, `translations.ts`) and Vitest test in `StaffApp.test.tsx`.

## Tool Verification Outputs (Phase 5)

### 1. Backend Ruff
Command:
```powershell
cd backend && python -m ruff check app tests/test_admin_settings_phase5_copy.py --statistics
```
Output:
```text
RUFF_EXIT=0
```

### 2. Backend Mypy Strict
Command:
```powershell
cd backend && python -m mypy --strict --explicit-package-bases --follow-imports=silent app/models/admin_settings.py app/services/infrastructure/admin_settings_copy.py app/api/v1/endpoints/admin_settings.py
```
Output:
```text
Success: no issues found in 3 source files
MYPY_EXIT=0
```

### 3. Backend Pytest
Targeted Phase 5 (`tests/test_admin_settings_phase5_copy.py`):
```text
tests/test_admin_settings_phase5_copy.py::test_copy_rbac_stepup_allowlist_and_live_db_move_refused PASSED [ 50%]
tests/test_admin_settings_phase5_copy.py::test_database_and_logs_copy_encrypted_at_rest_and_audited PASSED [100%]

============================== 2 passed, 1 warning in 1.03s ===================
```

Full suite run:
```text
SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)
110 passed, 1 skipped, 1 warning in 8.07s
```

### 4. Alembic Migration (SQLite)
```text
INFO  [alembic.runtime.migration] Running upgrade 023_admin_generated_reports -> 024_admin_data_copy_records, Add admin_data_copy_records table with PostgreSQL RLS.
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
Staff App Vitest:    Test Files 1 passed (1), Tests 10 passed (10)
TEST_EXIT=0
Customer App build:  dist/assets/index-CimpmMRJ.js  166.97 kB (built in 1.08s)
Staff App build:     dist/assets/index-BH3VnpBh.js  219.94 kB (built in 1.19s)
BUILD_EXIT=0
```

## Screenshots (Phase 5)
- English (Database Copy & Move Guard): `docs/conversion/screens/settings-phase5-database-en.png`
- Arabic RTL (Database Copy & Move Guard): `docs/conversion/screens/settings-phase5-database-ar.png`
- English (Logs Copy): `docs/conversion/screens/settings-phase5-logs-copy-en.png`
- Arabic RTL (Logs Copy): `docs/conversion/screens/settings-phase5-logs-copy-ar.png`

---

## Phase 6 Summary (Log File View and Chat History)
- **Backend Services & APIs**:
  - Added `AdminSettingsLogViewService` and `AdminSettingsChatHistoryService` in `backend/app/services/infrastructure/admin_settings_logs_chat.py` and endpoints in `backend/app/api/v1/endpoints/admin_settings.py`:
    - `GET /api/v1/admin/settings/logs/view`: `admin`-only, MFA step-up required (`enforce_logs_stepup`), read-only paginated & PII-masked log stream with level/search filters, no raw file download, audited via `ADMIN_SETTINGS_LOG_FILE_VIEW`.
    - `GET /api/v1/admin/settings/chat-history`: `admin`-only, returns conversation metadata (`message_count`, `flagged_count`, `first_message_at`, `last_message_at`, `channel`, `status`) ONLY, never returning message or summary text, audited via `ADMIN_SETTINGS_CHAT_HISTORY_VIEW`.
    - `POST /api/v1/admin/settings/chat-history/step-up` & `POST /api/v1/admin/settings/chat-history/{conversation_id}/unmask`: issues a separate `admin_chat_unmask` scoped HMAC token (`X-Chat-Unmask-Token`, refusing general `X-Logs-Stepup-Token` tokens with `403`) requiring a stated reason (`>= chat_unmask_reason_min_length`, default 10 chars) and logging every authorization/unmask/denial in `AuditLog`.
- **Staff UI**:
  - `apps/staff/src/components/AdminSettingsLogsViewSection.tsx` and `apps/staff/src/components/AdminSettingsChatHistorySection.tsx` mounted in `Logs` and `Chat history` tabs of `AdminSettingsConsole.tsx`, with EN/AR RTL strings (`adminSettingsClient.ts`, `types.ts`, `translations.ts`) and Vitest coverage in `StaffApp.test.tsx`.

## Tool Verification Outputs (Phase 6)

### 1. Backend Ruff
Command:
```powershell
cd backend && python -m ruff check app tests/test_admin_settings_phase6_logs_chat.py --statistics
```
Output:
```text
RUFF_EXIT=0
```

### 2. Backend Mypy Strict
Command:
```powershell
cd backend && python -m mypy --strict --explicit-package-bases --follow-imports=silent app/services/infrastructure/admin_settings_logs_chat.py app/api/v1/endpoints/admin_settings.py
```
Output:
```text
Success: no issues found in 2 source files
MYPY_EXIT=0
```

### 3. Backend Pytest
Targeted Phase 6 (`tests/test_admin_settings_phase6_logs_chat.py`):
```text
tests/test_admin_settings_phase6_logs_chat.py::test_phase6_rbac_no_direct_log_or_storage_file_routes PASSED [ 50%]
tests/test_admin_settings_phase6_logs_chat.py::test_phase6_masked_log_view_and_chat_history_metadata_vs_stated_reason_unmask PASSED [100%]

============================== 2 passed, 1 warning in 0.90s ===================
```

Full suite run:
```text
SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)
112 passed, 1 skipped, 1 warning in 8.08s
```

### 4. Frontend Typecheck, Tests & Build
Command:
```powershell
npm run typecheck && npm test && npm run build
```
Output:
```text
TYPECHECK_EXIT=0
Customer App Vitest: Test Files 1 passed (1), Tests 3 passed (3)
Staff App Vitest:    Test Files 1 passed (1), Tests 11 passed (11)
TEST_EXIT=0
Customer App build:  dist/assets/index-UPwR6u89.js  169.34 kB (built in 1.09s)
Staff App build:     dist/assets/index-BOHBIcwN.js  232.70 kB (built in 1.19s)
BUILD_EXIT=0
```

## Screenshots (Phase 6)
- English (Masked Log File View): `docs/conversion/screens/settings-phase6-logs-view-en.png`
- Arabic RTL (Masked Log File View): `docs/conversion/screens/settings-phase6-logs-view-ar.png`
- English (Chat History Metadata & Unmask): `docs/conversion/screens/settings-phase6-chat-history-en.png`
- Arabic RTL (Chat History Metadata & Unmask): `docs/conversion/screens/settings-phase6-chat-history-ar.png`

## Open Decisions for Owner
1. **Backup targets**: Confirm configured named storage locations / mount paths and S3 bucket policy before Phase 4/5 execution.
2. **Retention**: Confirm default retention period (currently 90 days per `docs/decisions.md`, configurable in admin settings) across backups, logs, and chat metadata.
3. **Unmasked fields**: Confirm which PII fields (if any) may ever be unmasked under emergency dual-control + stated reason (currently reports/logs remain strictly masked; chat text requires separate step-up + logged reason in Phase 6).

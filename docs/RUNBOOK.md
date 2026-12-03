# BankingAIPlatform — Operations Runbook

## Moving a Database (Backup-Then-Restore Procedure)

Moving a **live database** directly via filesystem move or Admin Settings Console copy/move operations is strictly prohibited and enforced by the API (`409 Conflict` + `ADMIN_SETTINGS_LIVE_DB_MOVE_REFUSED` audit log).

To relocate a database safely:

1. **Quiesce / Maintenance Window**: Place incoming traffic in maintenance mode and stop write workers against the active database.
2. **Run Encrypted Backup & Restore Verification**:
   - In the Staff Portal **Admin Settings Console -> Backup**, unlock MFA step-up and execute **Run Encrypted Backup & Restore Test** (`POST /api/v1/admin/settings/backup/run`) to a configured allow-listed target (`BACKUP_TARGETS`).
   - Verify that `status == "COMPLETED"`, `restore_status == "SUCCESS"`, and SHA-256 checksum validation passed.
3. **Provision Target Database & Restore**:
   - Provision the destination database instance (e.g., PostgreSQL 16 with RLS policies applied via `alembic upgrade head`).
   - Decrypt the verified `.bak.enc` snapshot using `LOG_ENCRYPTION_KEY` from the target host's secret store (never logged or committed) inside a private maintenance shell.
   - Restore data and run integrity checks (`alembic current`, row-count comparison, and `/api/v1/audit/verify`).
4. **Switch Connection String & Validate**:
   - Update `DATABASE_URL` in environment secrets, restart application instances, and confirm `GET /api/v1/health` and `GET /api/v1/audit/verify` report healthy/valid before reopening traffic.
5. **Cleanup**: Do not leave unencrypted snapshot copies or plaintext log exports on disk.

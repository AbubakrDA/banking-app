# Local Folder Cleanup Plan (`2026-11-29`)

> **Status:** Proposed only. **Nothing has been deleted yet.** Deletion will only proceed after explicit user confirmation of the approved paths.

## 1. Safe to delete (clean, has remote, nothing unpushed)

| Path | Remote | Commit | Branch |
|---|---|---|---|
| `D:\banking-e2e` | `https://github.com/AbubakrDA/banking-app` | `8379060` | `banking/e2e-2026-11-29` |
| `D:\banking-final` | `https://github.com/AbubakrDA/banking-app` | `3246152` | `banking/verify-2026-11-29` |
| `D:\banking-local` | `https://github.com/AbubakrDA/banking-app` | `9413a48` | `banking/run-local-verified-2026-11-29` |
| `D:\banking-run` | `https://github.com/AbubakrDA/banking-app` | `66ed976` | `banking/run-local-2026-11-29` |
| `D:\banking-update` | `https://github.com/AbubakrDA/banking-app` | `36321e8` | `banking/update-2026-11-27` |
| `D:\banking-update2` | `https://github.com/AbubakrDA/banking-app` | `bc6745e` | `banking/lint-split-2026-11-29` |
| `D:\banking-update3` | `https://github.com/AbubakrDA/banking-app` | `ae01735` | `banking/update-2026-11-29b` |
| `D:\banking-verify` | `https://github.com/AbubakrDA/banking-app` | `d93ebf5` | `banking/update-2026-11-27` |

## 2. Safe to delete after backup (has unpushed/uncommitted work, verified bundle in `D:\_backup_2026-11-29`)

| Path | Verified Bundle / Backup Artifacts | Notes |
|---|---|---|
| `D:\banking-lint2` | `D:\_backup_2026-11-29\banking-lint2-backup.bundle` (`banking-lint2-status.txt`, `banking-lint2-uncommitted.patch`) | 2 unpushed commits (`c726f91`, `4bf1ced`), 4 uncommitted modified files saved in patch. Bundle verified okay. |

## 3. Keep

| Path | Reason |
|---|---|
| `D:\banking-sqlite` | Active repository for current branch `banking/sqlite-local-2026-11-29` and cleanup logs. |
| `D:\banking-app` | Parent directory containing `D:\banking-app\banking-app`. |
| `D:\banking-app\banking-app` | Primary user workspace clone (`README.md` active in IDE); has 2 unpushed commits (`600d851`, `8419b29`) on `banking/update-2026-11-27`. Also backed up & verified at `D:\_backup_2026-11-29\banking-app-backup.bundle` (`banking-app-status.txt`). |
| `D:\_backup_2026-11-29` | Backup bundles, status snapshots, and uncommitted diff patch. |
| All other `D:\*` folders (non-`banking-*`) | Unrelated user/project folders outside the banking clones. |
| Any `.zip` files | None found in `D:\` or `D:\banking*`; rule: never delete any `.zip` file. |

# Security Scan Status — Phase 08

- **Bandit (`bandit 1.9.4`):** `VERIFIED` (ran on whole `backend/`, `backend/` without tests, and `backend/app`; findings recorded without suppression in `bandit_whole_backend.txt`, `bandit_backend_no_tests.txt`, `bandit_app.txt`, `bandit_app_ci_ll_ii.txt`)
- **Gitleaks:** `BLOCKED` (`gitleaks` CLI not installed on Windows host; recorded in `gitleaks.txt`)
- **Semgrep:** `BLOCKED` (`semgrep` CLI not installed / unsupported natively on Windows without WSL; recorded in `semgrep.txt`)

See `SECURITY_SCAN_SUMMARY.md` for details.

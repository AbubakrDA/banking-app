# Local Folder Cleanup Log

## 2026-11-29

### Part 1: Inventory

Command:
```powershell
$targets = @(
    "D:\banking-app",
    "D:\banking-app\banking-app",
    "D:\banking-e2e",
    "D:\banking-final",
    "D:\banking-lint2",
    "D:\banking-local",
    "D:\banking-run",
    "D:\banking-sqlite",
    "D:\banking-update",
    "D:\banking-update2",
    "D:\banking-update3",
    "D:\banking-verify"
)
# git config --get remote.origin.url, git rev-parse --abbrev-ref HEAD, git status --short, git log --branches --not --remotes --oneline
# Get-ChildItem -Path D:\ -Filter *.zip -File; Get-ChildItem -Path D:\banking* -Filter *.zip -File -Recurse
```

Output:
```text
D:\banking-app | git=NO
D:\banking-app\banking-app | git=YES | remote=https://github.com/AbubakrDA/banking-app.git | branch=banking/update-2026-11-27 (600d851) | uncommitted=0 | unpushed=2 | no_remote=False
   unpushed: 600d851 ""
   unpushed: 8419b29 feat: implement authentication and user management API endpoints
D:\banking-e2e | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/e2e-2026-11-29 (8379060) | uncommitted=0 | unpushed=0 | no_remote=False
D:\banking-final | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/verify-2026-11-29 (3246152) | uncommitted=0 | unpushed=0 | no_remote=False
D:\banking-lint2 | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/lint-fix-2026-11-29 (c726f91) | uncommitted=4 | unpushed=2 | no_remote=False
   status:  M backend/app/api/v1/endpoints/documents.py
   status:  M backend/app/api/v1/endpoints/health.py
   status:  M backend/app/core/security.py
   status:  M backend/app/services/infrastructure/telemetry.py
   unpushed: c726f91 fix(lint): handle S110 sites with explicit logging
   unpushed: 4bf1ced style(lint): resolve RUF012, SIM102, PIE810, UP046, RUF046
D:\banking-local | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/run-local-verified-2026-11-29 (9413a48) | uncommitted=0 | unpushed=0 | no_remote=False
D:\banking-run | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/run-local-2026-11-29 (66ed976) | uncommitted=0 | unpushed=0 | no_remote=False
D:\banking-sqlite | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/sqlite-local-2026-11-29 (684f73f) | uncommitted=0 | unpushed=0 | no_remote=False
D:\banking-update | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/update-2026-11-27 (36321e8) | uncommitted=0 | unpushed=0 | no_remote=False
D:\banking-update2 | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/lint-split-2026-11-29 (bc6745e) | uncommitted=0 | unpushed=0 | no_remote=False
D:\banking-update3 | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/update-2026-11-29b (ae01735) | uncommitted=0 | unpushed=0 | no_remote=False
D:\banking-verify | git=YES | remote=https://github.com/AbubakrDA/banking-app | branch=banking/update-2026-11-27 (d93ebf5) | uncommitted=0 | unpushed=0 | no_remote=False
--- ZIP FILES in D:\ and D:\banking* ---
(none)
```

### Part 1: Backups and Verification

Command:
```powershell
$backupDir = "D:\_backup_2026-11-29"
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
git -C "D:\banking-app\banking-app" status > "$backupDir\banking-app-status.txt"
git -C "D:\banking-app\banking-app" bundle create "$backupDir\banking-app-backup.bundle" --all
git bundle verify "$backupDir\banking-app-backup.bundle"

git -C "D:\banking-lint2" status > "$backupDir\banking-lint2-status.txt"
git -C "D:\banking-lint2" diff > "$backupDir\banking-lint2-uncommitted.patch"
git -C "D:\banking-lint2" bundle create "$backupDir\banking-lint2-backup.bundle" --all
git bundle verify "$backupDir\banking-lint2-backup.bundle"
```

Output:
```text
--- VERIFY banking-app-backup.bundle ---
D:/_backup_2026-11-29/banking-app-backup.bundle is okay
The bundle contains these 14 refs:
600d8519ad9e504aa6a0f9ecb2a0837b85f5485e refs/heads/banking/update-2026-11-27
247b53300484f4b995e507072dab700211f54844 refs/heads/main
b7baa8ad8c3bf6c600b6885aec565634923ab3ef refs/remotes/origin/HEAD
8379060567d8575b9960866b6fceababe568afe8 refs/remotes/origin/banking/e2e-2026-11-29
bc6745e4a635b538a2db4c3bd07c8a5b8e67f949 refs/remotes/origin/banking/lint-split-2026-11-29
735b87ba8a932ef10e46f078b791be931d2ffa56 refs/remotes/origin/banking/run-guide-2026-11-29
66ed97645e64b1b25aab547981e7686a653cb3e3 refs/remotes/origin/banking/run-local-2026-11-29
9413a484b76464f537a38d947a02492912e9229e refs/remotes/origin/banking/run-local-verified-2026-11-29
684f73f02912268f372c2e5ee3b49f489a067d36 refs/remotes/origin/banking/sqlite-local-2026-11-29
36321e8ad93f946847611dd17b129a830c92eac8 refs/remotes/origin/banking/update-2026-11-27
f758257d5b23a988d45e02f1df3424ea2965a694 refs/remotes/origin/banking/update-2026-11-29b
32461529fe91e5ce78cdeb3aa55f0b7ea6cb0898 refs/remotes/origin/banking/verify-2026-11-29
b7baa8ad8c3bf6c600b6885aec565634923ab3ef refs/remotes/origin/main
600d8519ad9e504aa6a0f9ecb2a0837b85f5485e HEAD
The bundle records a complete history.
The bundle uses this hash algorithm: sha1

--- VERIFY banking-lint2-backup.bundle ---
D:/_backup_2026-11-29/banking-lint2-backup.bundle is okay
The bundle contains these 8 refs:
c726f914da66f37d3ce9931537c245bd6e87102b refs/heads/banking/lint-fix-2026-11-29
bc6745e4a635b538a2db4c3bd07c8a5b8e67f949 refs/heads/banking/lint-split-2026-11-29
b7baa8ad8c3bf6c600b6885aec565634923ab3ef refs/heads/main
b7baa8ad8c3bf6c600b6885aec565634923ab3ef refs/remotes/origin/HEAD
bc6745e4a635b538a2db4c3bd07c8a5b8e67f949 refs/remotes/origin/banking/lint-split-2026-11-29
36321e8ad93f946847611dd17b129a830c92eac8 refs/remotes/origin/banking/update-2026-11-27
b7baa8ad8c3bf6c600b6885aec565634923ab3ef refs/remotes/origin/main
c726f914da66f37d3ce9931537c245bd6e87102b HEAD
The bundle records a complete history.
The bundle uses this hash algorithm: sha1
```

### Part 2: Update Active Repository (`D:\banking-sqlite`)

Command:
```powershell
Set-Location D:\banking-sqlite
git fetch --prune origin
$branches = git ls-remote --heads origin "refs/heads/banking/*" | ForEach-Object { ($_ -split "\s+")[1] -replace "^refs/heads/", "" }
foreach ($b in $branches) {
    git fetch --depth=200 origin "$b`:refs/remotes/origin/$b" 2>&1 | Out-Null
}
git status --short
```

Output:
```text
--- git status --short ---
(empty / clean)
--- remote banking/* branch tips ---
banking/e2e-2026-11-29 | 8379060 | fix(lint): narrow non-boundary BLE001 sites
banking/lint-split-2026-11-29 | bc6745e | docs(lint): list the nine broad except sites for review
banking/run-guide-2026-11-29 | 735b87b | docs(run): add local run guide for Docker and native options
banking/run-local-2026-11-29 | 66ed976 | feat(setup): add deployment_mode (docker/native/cloud), CloudDeployProvider stub, bilingual setup UI, and tests
banking/run-local-verified-2026-11-29 | 9413a48 | docs(run): record local run results on 2026-11-29
banking/sqlite-local-2026-11-29 | 684f73f | docs(run): SQLite as default local path, RLS caveat, seed instructions
banking/update-2026-11-27 | 36321e8 | docs(evidence): record RLS pytest result and manual psql replay
banking/update-2026-11-29b | f758257 | chore(lint): approve two fail-closed BLE001 suppressions
banking/verify-2026-11-29 | 3246152 | docs(e2e): record live RLS and Docker run results; correct earlier Docker claim
```

### Part 4: Deletion Execution (`2026-11-29T15:44:06+02:00` – `2026-11-29T15:44:37+02:00`)

Approved folders (8): `D:\banking-e2e`, `D:\banking-final`, `D:\banking-local`, `D:\banking-run`, `D:\banking-update`, `D:\banking-update2`, `D:\banking-update3`, `D:\banking-verify`.
Not approved (untouched): `D:\banking-lint2`, `D:\_backup_2026-11-29`, `D:\banking-sqlite`, `D:\banking-app`, `D:\banking-app\banking-app`.

Pre-deletion process check & per-folder verification output:
```text
=== PROCESS CHECK (excluding current PID 6288) ===
No external running processes referencing any of the 8 approved folders.

=== [2026-11-29T15:44:06+02:00] CHECKING D:\banking-e2e ===
remote.origin.url: https://github.com/AbubakrDA/banking-app
status count: 0
unpushed count: 0
HEAD: 8379060567d8575b9960866b6fceababe568afe8
branch -r --contains HEAD:   origin/banking/e2e-2026-11-29,   origin/banking/run-guide-2026-11-29,   origin/banking/run-local-verified-2026-11-29,   origin/banking/sqlite-local-2026-11-29,   origin/banking/update-2026-11-29b,   origin/banking/verify-2026-11-29
[2026-11-29T15:44:08+02:00] DELETED D:\banking-e2e | exists_after=False

=== [2026-11-29T15:44:08+02:00] CHECKING D:\banking-final ===
remote.origin.url: https://github.com/AbubakrDA/banking-app
status count: 0
unpushed count: 0
HEAD: 32461529fe91e5ce78cdeb3aa55f0b7ea6cb0898
branch -r --contains HEAD:   origin/banking/verify-2026-11-29
[2026-11-29T15:44:12+02:00] DELETED D:\banking-final | exists_after=False

=== [2026-11-29T15:44:12+02:00] CHECKING D:\banking-local ===
remote.origin.url: https://github.com/AbubakrDA/banking-app
status count: 0
unpushed count: 0
HEAD: 9413a484b76464f537a38d947a02492912e9229e
branch -r --contains HEAD:   origin/banking/run-local-verified-2026-11-29,   origin/banking/sqlite-local-2026-11-29
[2026-11-29T15:44:16+02:00] DELETED D:\banking-local | exists_after=False

=== [2026-11-29T15:44:16+02:00] CHECKING D:\banking-run ===
remote.origin.url: https://github.com/AbubakrDA/banking-app
status count: 0
unpushed count: 0
HEAD: 66ed97645e64b1b25aab547981e7686a653cb3e3
branch -r --contains HEAD:   origin/banking/e2e-2026-11-29,   origin/banking/run-guide-2026-11-29,   origin/banking/run-local-2026-11-29,   origin/banking/run-local-verified-2026-11-29,   origin/banking/sqlite-local-2026-11-29,   origin/banking/update-2026-11-29b,   origin/banking/verify-2026-11-29
[2026-11-29T15:44:20+02:00] DELETED D:\banking-run | exists_after=False

=== [2026-11-29T15:44:20+02:00] CHECKING D:\banking-update ===
remote.origin.url: https://github.com/AbubakrDA/banking-app
status count: 0
unpushed count: 0
HEAD: 36321e8ad93f946847611dd17b129a830c92eac8
branch -r --contains HEAD:   origin/banking/e2e-2026-11-29,   origin/banking/lint-split-2026-11-29,   origin/banking/run-guide-2026-11-29,   origin/banking/run-local-2026-11-29,   origin/banking/run-local-verified-2026-11-29,   origin/banking/sqlite-local-2026-11-29,   origin/banking/update-2026-11-27,   origin/banking/update-2026-11-29b,   origin/banking/verify-2026-11-29
[2026-11-29T15:44:25+02:00] DELETED D:\banking-update | exists_after=False

=== [2026-11-29T15:44:25+02:00] CHECKING D:\banking-update2 ===
remote.origin.url: https://github.com/AbubakrDA/banking-app
status count: 0
unpushed count: 0
HEAD: bc6745e4a635b538a2db4c3bd07c8a5b8e67f949
branch -r --contains HEAD:   origin/banking/e2e-2026-11-29,   origin/banking/lint-split-2026-11-29,   origin/banking/run-guide-2026-11-29,   origin/banking/run-local-2026-11-29,   origin/banking/run-local-verified-2026-11-29,   origin/banking/sqlite-local-2026-11-29,   origin/banking/update-2026-11-29b,   origin/banking/verify-2026-11-29
[2026-11-29T15:44:28+02:00] DELETED D:\banking-update2 | exists_after=False

=== [2026-11-29T15:44:28+02:00] CHECKING D:\banking-update3 ===
remote.origin.url: https://github.com/AbubakrDA/banking-app
status count: 0
unpushed count: 0
HEAD: ae01735e154af193a213386ab7ef4e670d6a1f1a
branch -r --contains HEAD:   origin/banking/run-guide-2026-11-29,   origin/banking/run-local-verified-2026-11-29,   origin/banking/sqlite-local-2026-11-29,   origin/banking/update-2026-11-29b,   origin/banking/verify-2026-11-29
[2026-11-29T15:44:32+02:00] DELETED D:\banking-update3 | exists_after=False

=== [2026-11-29T15:44:32+02:00] CHECKING D:\banking-verify ===
remote.origin.url: https://github.com/AbubakrDA/banking-app
status count: 0
unpushed count: 0
HEAD: d93ebf51d6b37ae64a32b72f98e0da46e9d7cf4c
branch -r --contains HEAD:   origin/banking/e2e-2026-11-29,   origin/banking/lint-split-2026-11-29,   origin/banking/run-guide-2026-11-29,   origin/banking/run-local-2026-11-29,   origin/banking/run-local-verified-2026-11-29,   origin/banking/sqlite-local-2026-11-29,   origin/banking/update-2026-11-27,   origin/banking/update-2026-11-29b,   origin/banking/verify-2026-11-29
[2026-11-29T15:44:37+02:00] DELETED D:\banking-verify | exists_after=False
```

Post-deletion verification:
- Remaining banking/backup folders in `D:\`: `banking-app`, `banking-lint2`, `banking-sqlite`, `_backup_2026-11-29` (plus unrelated user folders).
- `D:\banking-lint2` remains untouched (`M` on 4 files preserved).
- `D:\_backup_2026-11-29` remains untouched (`banking-app-backup.bundle`, `banking-app-status.txt`, `banking-lint2-backup.bundle`, `banking-lint2-status.txt`, `banking-lint2-uncommitted.patch`).

### Part 4b: Deletion of `D:\banking-lint2` (`2026-11-29T17:31:54+02:00` – `2026-11-29T17:31:55+02:00`)

Approved by user after review of `docs/conversion/lint2-review.md` (`bdfe050`); all 5 `ask` hunks discarded (preserved in `D:\_backup_2026-11-29\banking-lint2-uncommitted.patch` and `banking-lint2-backup.bundle`).

```text
=== [2026-11-29T17:31:54+02:00] PRE-DELETION CHECKS FOR D:\banking-lint2 ===
Process check: No external running process references banking-lint2.
D:/_backup_2026-11-29/banking-lint2-backup.bundle is okay
Patch exists: True
remote.origin.url: https://github.com/AbubakrDA/banking-app
status count: 4
unpushed count: 2
[2026-11-29T17:31:55+02:00] DELETED D:\banking-lint2 | exists_after=False
```

Remaining banking/backup folders in `D:\`: `banking-app`, `banking-sqlite`, `_backup_2026-11-29`.

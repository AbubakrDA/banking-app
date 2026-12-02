# Review of Uncommitted Edits in `D:\banking-lint2`

## Step 1: Backup Confirmation

- **Bundle verification (`git bundle verify D:\_backup_2026-11-29\banking-lint2-backup.bundle`):**
  - Result: `D:/_backup_2026-11-29/banking-lint2-backup.bundle is okay` (`8 refs`, `The bundle records a complete history.`).
- **Base commit in `D:\banking-lint2`:** `c726f914da66f37d3ce9931537c245bd6e87102b` (`banking/lint-fix-2026-11-29`).
- **Patch apply check on temporary clone `D:\_check_lint2`:**
  - Direct `git apply --check D:\_backup_2026-11-29\banking-lint2-uncommitted.patch` exited `128` (`error: No valid patches in input`) because PowerShell 5 `>` redirection wrote the file in UTF-16LE.
  - Piping decoded text (`Get-Content D:\_backup_2026-11-29\banking-lint2-uncommitted.patch | git -C D:\_check_lint2 apply --check -`) exited `0` cleanly (1 trailing-whitespace warning on `health.py` `import logging`).
  - Temporary `D:\_check_lint2` was removed after verification; `D:\_backup_2026-11-29` and `D:\banking-lint2` were not modified.

## Step 2: Hunk-by-Hunk Review

| # | File & Lines | Change (1 sentence) | Category | Recommendation |
|---|---|---|---|---|
| 1 | `backend/app/api/v1/endpoints/documents.py:276-280` | Narrows `except Exception as exc:` to `except OSError as exc:` around `StorageService.delete_file`. | behaviour change | **ask** |
| 2 | `backend/app/api/v1/endpoints/health.py:1-9` | Adds `import logging` and `from sqlalchemy.exc import SQLAlchemyError` to support hunk 3. | lint-only | **discard** (unused without hunk 3) |
| 3 | `backend/app/api/v1/endpoints/health.py:23-36` | Narrows `except Exception as e:` to `except (SQLAlchemyError, OSError, TimeoutError) as e:` and logs a warning in `health_check`. | behaviour change | **ask** |
| 4 | `backend/app/core/security.py:2-9` | Adds `import logging` to support hunk 5. | lint-only | **discard** (unused without hunk 5) |
| 5 | `backend/app/core/security.py:20-26` | Narrows `except Exception:` to `except (ValueError, TypeError, AttributeError, UnicodeEncodeError) as exc:` and logs a warning in `verify_password`. | security-relevant | **ask** |
| 6 | `backend/app/services/infrastructure/telemetry.py:3-8` | Adds `from sqlalchemy.exc import SQLAlchemyError` to support hunks 7 and 8. | lint-only | **discard** (unused without hunks 7–8) |
| 7 | `backend/app/services/infrastructure/telemetry.py:54-59` | Narrows `except Exception:` to `except (SQLAlchemyError, OSError, TimeoutError) as exc:` and logs a warning in DB telemetry check. | behaviour change | **ask** |
| 8 | `backend/app/services/infrastructure/telemetry.py:86-90` | Narrows `except Exception as exc:` to `except (SQLAlchemyError, OSError, TimeoutError) as exc:` around backup telemetry query. | behaviour change | **ask** |

## Step 3: Keep Safe Changes

Skipped: **0 hunks** are marked **keep** (the 3 `lint-only` import hunks exist solely to support the 5 `ask` `except`-narrowing hunks and would introduce `F401` unused-import lint errors on their own). No `banking/lint2-kept-2026-11-29` branch was created.

## Step 4: Summary for Approval

### 1. Hunk Counts by Category
- **lint-only:** 3 (all `discard` unless their corresponding `ask` hunks are approved)
- **behaviour change:** 4 (all `ask`)
- **security-relevant:** 1 (`ask`)

### 2. `ask` Hunks (Exact Lines)

#### Hunk 1 — `backend/app/api/v1/endpoints/documents.py:276-280` (behaviour change)
```diff
     # Remove from storage
     try:
         StorageService.delete_file(current_user.tenant_id, doc.storage_path)
-    except Exception as exc:
+    except OSError as exc:
         logging.getLogger(__name__).warning("Failed to delete storage file: %s", type(exc).__name__)
```

#### Hunk 3 — `backend/app/api/v1/endpoints/health.py:23-36` (behaviour change; requires Hunk 2 imports)
```diff
     try:
         await db.execute(text("SELECT 1"))
         components["database"] = ComponentStatus(status="healthy", details="PostgreSQL connected")
-    except Exception as e:
+    except (SQLAlchemyError, OSError, TimeoutError) as e:
+        logging.getLogger(__name__).warning("Health database check failed: %s", type(e).__name__)
         components["database"] = ComponentStatus(status="degraded", details=f"Database unready: {str(e)[:50]}")
```

#### Hunk 5 — `backend/app/core/security.py:20-26` (security-relevant; requires Hunk 4 import)
```diff
         salt, expected_hex = hashed_password.split("$", 1)
         key = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), 100000)
         return hmac.compare_digest(key.hex(), expected_hex)
-    except Exception:
+    except (ValueError, TypeError, AttributeError, UnicodeEncodeError) as exc:
+        logging.getLogger(__name__).warning("Password verification failed: %s", type(exc).__name__)
         return False
```

#### Hunk 7 — `backend/app/services/infrastructure/telemetry.py:54-59` (behaviour change; requires Hunk 6 import)
```diff
                     details={"connections_active": 12, "pool_size": 20, "vector_indexes": "HNSW"},
                 )
             )
-        except Exception:
+        except (SQLAlchemyError, OSError, TimeoutError) as exc:
+            logging.getLogger(__name__).warning("Telemetry DB check failed: %s", type(exc).__name__)
             services.append(
```

#### Hunk 8 — `backend/app/services/infrastructure/telemetry.py:86-90` (behaviour change; requires Hunk 6 import)
```diff
             if b_rec:
                 created_ts = b_rec.created_at.strftime("%H:%M UTC")
                 backup_status = f"Verified Clean ({b_rec.backup_type} at {created_ts})"
-        except Exception as exc:
+        except (SQLAlchemyError, OSError, TimeoutError) as exc:
             logging.getLogger(__name__).warning("Backup telemetry query failed: %s", type(exc).__name__)
```

### 3. Kept Branch Ruff & Pytest
- Not applicable (no `keep` hunks, so no kept branch was created).

### 4. Kept Branch Commit Hash
- `none`

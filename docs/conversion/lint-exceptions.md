# Broad `except` Sites for Review (`BLE001` / `S110`)

No `except Exception` clause was narrowed in this commit so behaviour remains unchanged pending review. Below are all 9 Ruff `BLE001` / `S110` findings across the 7 `try/except` sites in `backend/app/`:

| # | File | Line | Ruff Rule(s) | Current `except` | Operations in `try` Block | Exceptions It Can Actually Raise | Recommendation |
|---|---|---|---|---|---|---|---|
| 1–2 | `backend/app/api/v1/endpoints/documents.py` | `278` | `S110`, `BLE001` | `except Exception: pass` | `StorageService.delete_file(...)` | `OSError`, `PermissionError` (local disk) | **Narrow** to `OSError` and log a warning instead of silent `pass` |
| 3 | `backend/app/api/v1/endpoints/health.py` | `26` | `BLE001` | `except Exception as e:` | `await db.execute(text("SELECT 1"))` | `SQLAlchemyError`, `OSError`, `TimeoutError`, driver errors | **Narrow** to `(SQLAlchemyError, OSError, TimeoutError)` or **keep broad** so `/health` never 500s |
| 4 | `backend/app/core/security.py` | `23` | `BLE001` | `except Exception:` | `hashed_password.split("$", 1)`, `pbkdf2_hmac`, `compare_digest` | `ValueError`, `TypeError`, `AttributeError`, `UnicodeEncodeError` | **Narrow** to `(ValueError, TypeError, AttributeError, UnicodeEncodeError)` |
| 5 | `backend/app/core/security.py` | `114` | `BLE001` | `except Exception:` | JWT split, base64url decode, `json.loads`, HMAC & `exp` checks | `ValueError`, `TypeError`, `KeyError`, `UnicodeDecodeError` | **Ask / Keep broad** (fail-closed auth boundary) or narrow to `(ValueError, TypeError, KeyError, UnicodeDecodeError)` |
| 6 | `backend/app/services/document/scanner.py` | `68` | `BLE001` | `except Exception as exc:` | `ClamAVScanner` socket connect/send/recv/decode | `OSError`, `TimeoutError`, `ConnectionError`, `UnicodeDecodeError` | **Keep broad** (fail-closed malware quarantine boundary) |
| 7 | `backend/app/services/infrastructure/telemetry.py` | `56` | `BLE001` | `except Exception:` | `await db.execute(text("SELECT 1"))` | `SQLAlchemyError`, `OSError`, `TimeoutError` | **Narrow** to `(SQLAlchemyError, OSError, TimeoutError)` |
| 8–9 | `backend/app/services/infrastructure/telemetry.py` | `119` | `S110`, `BLE001` | `except Exception: pass` | `await db.execute(b_stmt)` | `SQLAlchemyError`, `OSError`, `TimeoutError` | **Narrow** to `(SQLAlchemyError, OSError, TimeoutError)` and log warning |

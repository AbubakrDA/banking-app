# Banking Tool & Protocol Inventory

This inventory lists all registered tools in `backend/app/services/tools/` and all methods on `BankingAPI` (`backend/app/services/banking/protocol.py`), grouped by domain per `docs/architecture/reference-design.md`.

## 1. Accounts Domain (`backend/app/services/tools/domains/accounts.py`)

| Name | Origin | Required Roles | Service Layer Call | Access / Ownership Rule |
|---|---|---|---|---|
| `get_balances` | `gateway.py` / `accounts` domain | `customer`, `employee`, `risk_officer`, `admin` | `BankingService.list_accounts` -> `BankingAPI.list_accounts` | `customer`: own accounts only; staff: requires written `reason`; `hr`/`marketing` refused |
| `get_account_detail` | `protocol.get_account` | `customer`, `employee`, `risk_officer`, `admin` | `BankingService.get_account` -> `BankingAPI.get_account` | `customer`: cross-customer returns `ResourceNotFoundError` (`404`); staff: requires `reason` |
| `search_customers` | `protocol.search_customers` | `employee`, `risk_officer`, `admin` | `BankingService.search_customers` -> `BankingAPI.search_customers` | Staff-only with written `reason`; `customer`, `hr`, `marketing` refused |

## 2. Transactions Domain (`backend/app/services/tools/domains/transactions.py`)

| Name | Origin | Required Roles | Service Layer Call | Access / Ownership Rule |
|---|---|---|---|---|
| `get_recent_transactions` | `gateway.py` / `protocol.list_transactions` | `customer`, `employee`, `risk_officer`, `admin` | `BankingService.list_transactions` -> `BankingAPI.list_transactions` | `customer`: own account/transactions only (`404` on mismatch); staff: requires `reason`; `hr`/`marketing` refused |
| `create_transfer` | `BankingService.create_transfer` | `customer` | `BankingService.create_transfer` | Customer-owned source account only; high-risk maker-checker gate; cross-border/sanctions flags stay `False` by default |
| `decide_transfer_approval` | `BankingService.decide_transfer_approval` | `admin` | `BankingService.decide_transfer_approval` | Admin-only; requester cannot self-approve (`SELF_APPROVAL_FORBIDDEN`) |

## 3. Credit Domain (`backend/app/services/tools/domains/credit.py`)

| Name | Origin | Required Roles | Service Layer Call | Access / Ownership Rule |
|---|---|---|---|---|
| `list_cards` | `protocol.list_cards` | `customer`, `employee`, `risk_officer`, `admin` | `BankingService.list_cards` -> `BankingAPI.list_cards` | `customer`: own cards only; staff: requires `reason`; `hr`/`marketing` refused |
| `block_card` | `gateway.py` / `cards` endpoint | `customer` | `BankingService.list_cards`, `BankingService.update_card_status` | Customer-only; ownership check (`404` on mismatch); card_last4 masked output |
| `get_credit_card_summary` | `credit` domain (over `protocol.list_cards` + `list_accounts`) | `customer`, `employee`, `risk_officer`, `admin` | `BankingService.list_cards`, `BankingService.list_accounts` | Filters `card_type == "credit"` & customer accounts via service layer; `hr`/`marketing` refused |

## 4. Other (Policy RAG & Dev Bootstrap)

| Name | Origin | Disposition | Notes |
|---|---|---|---|
| `search_approved_policies` | `gateway.py` (`PolicyRetrievalService.search_approved`) | Policy RAG helper (shared) | Strictly filters `PolicyDocument.status == "approved"` within `user.tenant_id`; available to all authenticated banking roles |
| `seed_dev_data` | `protocol.seed_dev_data` | Internal dev/test fixture only | Never exposed as an AI tool (`ENVIRONMENT in ("development", "test")` only) |

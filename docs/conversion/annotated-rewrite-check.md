# FastAPI `Annotated` Rewrite Security Wiring Check

Comparison of every route's security dependencies (`require_roles`, `require_surface`, `get_current_user`, `get_staff_access_reason`) between pre-rewrite `d93ebf5` and the `Annotated` B008 rewrite.

- Total route handlers checked: **91**
- Dependency mismatches: **0**

| File | Handler | Security Dependencies | Match | Parameter Order |
|---|---|---|---|---|
| `accounts.py` | `list_accounts` | `get_staff_access_reason ; require_roles('customer', 'employee', 'risk_officer', 'admin') ; require_surface('both')` | `YES` | `unchanged` |
| `accounts.py` | `get_account` | `get_staff_access_reason ; require_roles('customer', 'employee', 'risk_officer', 'admin') ; require_surface('both')` | `YES` | `unchanged` |
| `admin.py` | `list_admin_users` | `require_roles('admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `admin.py` | `get_admin_config` | `require_roles('admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `analytics.py` | `get_kpis` | `get_current_user` | `YES` | `unchanged` |
| `analytics.py` | `list_insights` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `analytics.py` | `generate_insights` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `analytics.py` | `acknowledge_insight` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `analytics.py` | `list_organizational_memory` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `analytics.py` | `create_organizational_memory` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `analytics.py` | `query_copilot` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `analytics.py` | `list_reports` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `analytics.py` | `generate_report` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `analytics.py` | `export_report` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `approvals.py` | `list_pending_approvals` | `require_roles('risk_officer', 'admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `approvals.py` | `approve_transfer` | `require_roles('admin') ; require_surface('staff')` | `YES` | `reordered (depends before defaults)` |
| `approvals.py` | `reject_transfer` | `require_roles('admin') ; require_surface('staff')` | `YES` | `reordered (depends before defaults)` |
| `audit.py` | `list_audit_logs` | `require_roles('risk_officer', 'admin') ; require_surface('staff')` | `YES` | `reordered (depends before defaults)` |
| `audit.py` | `verify_audit_chain` | `require_roles('risk_officer', 'admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `auth.py` | `login` | `none` | `YES` | `unchanged` |
| `auth.py` | `get_current_user_profile` | `require_roles(*BANKING_ROLES) ; require_surface('both')` | `YES` | `unchanged` |
| `auth.py` | `list_tenant_users` | `require_roles('admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `auth.py` | `create_tenant_user` | `require_roles('admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `backup.py` | `get_backup_status` | `get_current_user` | `YES` | `unchanged` |
| `backup.py` | `trigger_backup` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `backup.py` | `get_backup_history` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `backup.py` | `execute_restore_drill` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `backup.py` | `get_drill_history` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `backup.py` | `get_retention_policy` | `get_current_user` | `YES` | `unchanged` |
| `backup.py` | `update_retention_policy` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `backup.py` | `prune_expired_backups` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `cards.py` | `list_cards` | `get_staff_access_reason ; require_roles('customer', 'employee', 'risk_officer', 'admin') ; require_surface('both')` | `YES` | `unchanged` |
| `cards.py` | `update_card_status` | `require_roles('customer') ; require_surface('customer')` | `YES` | `unchanged` |
| `chat.py` | `chat_turn` | `get_staff_access_reason ; require_roles('customer', 'employee', 'risk_officer', 'admin', 'hr', 'marketing') ; require_surface('both')` | `YES` | `unchanged` |
| `customers.py` | `get_my_customer_profile` | `require_roles('customer') ; require_surface('customer')` | `YES` | `unchanged` |
| `customers.py` | `search_customers` | `get_staff_access_reason ; require_roles('employee', 'risk_officer', 'admin') ; require_surface('staff')` | `YES` | `reordered (depends before defaults)` |
| `documents.py` | `upload_document` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `documents.py` | `list_documents` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `documents.py` | `get_document` | `get_current_user` | `YES` | `unchanged` |
| `documents.py` | `download_document` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `documents.py` | `delete_document` | `get_current_user` | `YES` | `unchanged` |
| `enterprise.py` | `get_branding` | `get_current_user` | `YES` | `unchanged` |
| `enterprise.py` | `update_branding` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `enterprise.py` | `list_staff_users` | `get_current_user` | `YES` | `unchanged` |
| `enterprise.py` | `invite_staff_user` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `enterprise.py` | `update_staff_role` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `enterprise.py` | `get_security_posture` | `get_current_user` | `YES` | `unchanged` |
| `enterprise.py` | `revoke_user_session` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `enterprise.py` | `list_audit_logs` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `enterprise.py` | `verify_audit_logs` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `enterprise.py` | `export_audit_logs` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `enterprise.py` | `get_model_config` | `get_current_user` | `YES` | `unchanged` |
| `enterprise.py` | `update_model_config` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `health.py` | `health_check` | `none` | `YES` | `unchanged` |
| `infrastructure.py` | `get_infrastructure_dashboard` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `infrastructure.py` | `get_scaling_policy` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `infrastructure.py` | `get_tenant_quota` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `integrations.py` | `integration_status` | `require_roles('employee', 'risk_officer', 'admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `integrations.py` | `mobile_money_payout` | `require_roles('customer', 'employee', 'admin') ; require_surface('both')` | `YES` | `unchanged` |
| `integrations.py` | `agent_network_cash_in` | `require_roles('employee', 'admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `knowledge.py` | `create_collection` | `require_roles('owner', 'admin', 'agent')` | `YES` | `unchanged` |
| `knowledge.py` | `list_collections` | `get_current_user` | `YES` | `unchanged` |
| `knowledge.py` | `create_document` | `require_roles('owner', 'admin', 'agent')` | `YES` | `unchanged` |
| `knowledge.py` | `list_documents` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `knowledge.py` | `get_document` | `get_current_user` | `YES` | `unchanged` |
| `knowledge.py` | `delete_document` | `require_roles('owner', 'admin', 'agent')` | `YES` | `unchanged` |
| `knowledge.py` | `query_knowledge_base` | `get_current_user` | `YES` | `unchanged` |
| `memory.py` | `create_memory` | `require_roles('owner', 'admin', 'agent')` | `YES` | `unchanged` |
| `memory.py` | `list_customer_memories` | `get_current_user` | `YES` | `reordered (depends before defaults)` |
| `memory.py` | `get_customer_memory_context` | `get_current_user` | `YES` | `unchanged` |
| `memory.py` | `delete_memory` | `require_roles('owner', 'admin', 'agent')` | `YES` | `unchanged` |
| `memory.py` | `purge_customer_memories` | `require_roles('owner', 'admin', 'agent')` | `YES` | `unchanged` |
| `policies.py` | `list_policies` | `require_roles('customer', 'employee', 'risk_officer', 'admin', 'hr', 'marketing') ; require_surface('both')` | `YES` | `unchanged` |
| `policies.py` | `upload_policy` | `require_roles('employee', 'admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `policies.py` | `approve_policy` | `require_roles('admin') ; require_surface('staff')` | `YES` | `reordered (depends before defaults)` |
| `policies.py` | `reject_policy` | `require_roles('admin') ; require_surface('staff')` | `YES` | `reordered (depends before defaults)` |
| `risk.py` | `list_risk_alerts` | `require_roles('risk_officer', 'admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `risk.py` | `update_risk_alert` | `require_roles('risk_officer', 'admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `risk.py` | `get_sanctions_status` | `require_roles('risk_officer', 'admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `tenants.py` | `get_current_tenant` | `require_roles('employee', 'risk_officer', 'admin') ; require_surface('staff')` | `YES` | `unchanged` |
| `tools.py` | `list_registered_tools` | `require_roles('owner', 'admin', 'agent')` | `YES` | `unchanged` |
| `tools.py` | `execute_tool` | `get_current_user` | `YES` | `unchanged` |
| `tools.py` | `list_executions` | `require_roles('owner', 'admin', 'agent')` | `YES` | `reordered (depends before defaults)` |
| `tools.py` | `get_execution_detail` | `require_roles('owner', 'admin', 'agent')` | `YES` | `unchanged` |
| `tools.py` | `approve_tool_execution` | `require_roles(['owner', 'admin'])` | `YES` | `unchanged` |
| `tools.py` | `reject_tool_execution` | `require_roles(['owner', 'admin'])` | `YES` | `unchanged` |
| `tools.py` | `list_mcp_servers` | `require_roles('owner', 'admin', 'agent')` | `YES` | `unchanged` |
| `tools.py` | `register_mcp_server` | `require_roles('owner', 'admin')` | `YES` | `unchanged` |
| `transactions.py` | `list_transactions` | `get_staff_access_reason ; require_roles('customer', 'employee', 'risk_officer', 'admin') ; require_surface('both')` | `YES` | `reordered (depends before defaults)` |
| `transfers.py` | `list_transfers` | `get_staff_access_reason ; require_roles('customer', 'employee', 'risk_officer', 'admin') ; require_surface('both')` | `YES` | `unchanged` |
| `transfers.py` | `create_transfer` | `require_roles('customer') ; require_surface('customer')` | `YES` | `reordered (depends before defaults)` |

import json
from typing import Any


class BudgetExceededError(Exception):
    """Raised cleanly when per-request or per-session token budget is exceeded."""

    def __init__(self, scope: str, used: int, limit: int) -> None:
        self.scope = scope
        self.used = used
        self.limit = limit
        super().__init__(
            f"Agent {scope} token budget exceeded ({used} > {limit}). Please start a shorter query or new session."
        )


class LoopDetectedError(Exception):
    """Raised cleanly when identical tool calls exceed the loop-protection threshold."""

    def __init__(self, tool_name: str, repeat_count: int, limit: int) -> None:
        self.tool_name = tool_name
        self.repeat_count = repeat_count
        self.limit = limit
        super().__init__(
            f"Loop protection stopped repeated calls to tool '{tool_name}' ({repeat_count} > {limit})."
        )


class SessionBudgetLedger:
    """In-memory per-tenant, per-session token consumption ledger."""

    def __init__(self) -> None:
        self._usage: dict[tuple[str, str], int] = {}

    def get_used(self, tenant_id: str, session_id: str) -> int:
        return self._usage.get((tenant_id, session_id), 0)

    def add_usage(self, tenant_id: str, session_id: str, tokens: int) -> int:
        key = (tenant_id, session_id)
        updated = self._usage.get(key, 0) + tokens
        self._usage[key] = updated
        return updated


default_session_budget_ledger = SessionBudgetLedger()


class RequestBudgetTracker:
    """Tracks per-request/per-session token budgets and identical tool-call repetitions."""

    def __init__(
        self,
        *,
        tenant_id: str,
        session_id: str,
        max_request_tokens: int = 2000,
        max_session_tokens: int = 10000,
        max_identical_tool_calls: int = 3,
        ledger: SessionBudgetLedger | None = None,
    ) -> None:
        self.tenant_id = tenant_id
        self.session_id = session_id
        self.max_request_tokens = max_request_tokens
        self.max_session_tokens = max_session_tokens
        self.max_identical_tool_calls = max_identical_tool_calls
        self.ledger = ledger or SessionBudgetLedger()
        self.request_tokens = 0
        self._tool_call_counts: dict[str, int] = {}

    @staticmethod
    def estimate_tokens(text: str) -> int:
        if not text:
            return 0
        return max(1, (len(text) + 3) // 4)

    def consume_text(self, text: str) -> int:
        return self.consume_tokens(self.estimate_tokens(text))

    def consume_tokens(self, tokens: int) -> int:
        projected_request = self.request_tokens + tokens
        if projected_request > self.max_request_tokens:
            raise BudgetExceededError("request", projected_request, self.max_request_tokens)

        session_used = self.ledger.get_used(self.tenant_id, self.session_id)
        projected_session = session_used + tokens
        if projected_session > self.max_session_tokens:
            raise BudgetExceededError("session", projected_session, self.max_session_tokens)

        self.request_tokens = projected_request
        self.ledger.add_usage(self.tenant_id, self.session_id, tokens)
        return self.request_tokens

    def record_tool_call(self, tool_name: str, params: dict[str, Any] | None = None) -> int:
        canonical_params = json.dumps(params or {}, sort_keys=True, default=str)
        sig = f"{tool_name}:{canonical_params}"
        count = self._tool_call_counts.get(sig, 0) + 1
        self._tool_call_counts[sig] = count
        if count > self.max_identical_tool_calls:
            raise LoopDetectedError(tool_name, count, self.max_identical_tool_calls)
        return count

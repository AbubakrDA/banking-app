import time
import uuid
from datetime import UTC, datetime
from typing import Any, Protocol

from pydantic import BaseModel, Field

_ALLOWED_METADATA_KEYS = frozenset({
    "intent",
    "language",
    "domain",
    "tool_name",
    "contains_pii",
    "token_count",
    "route",
    "provider_name",
    "blocked",
    "stop_reason",
    "citation_count",
})


class AgentSpan(BaseModel):
    """Identifier-only trace span for agent steps and tool calls (never contains raw PII)."""

    trace_id: str
    span_id: str
    step_name: str
    tenant_id: str
    user_id: str
    session_id: str
    domain: str | None = None
    tool_name: str | None = None
    status: str = "ok"
    duration_ms: float = 0.0
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, str | int | float | bool] = Field(default_factory=dict)


class TraceExporter(Protocol):
    """Pluggable trace exporter interface."""

    def export(self, span: AgentSpan) -> None:
        ...


class NoopTraceExporter:
    """Default no-op trace exporter."""

    def export(self, span: AgentSpan) -> None:
        return None


class InMemoryTraceExporter:
    """In-memory trace exporter for tests and local diagnostics."""

    def __init__(self) -> None:
        self.spans: list[AgentSpan] = []

    def export(self, span: AgentSpan) -> None:
        self.spans.append(span)


def _sanitize_metadata(raw: dict[str, Any] | None) -> dict[str, str | int | float | bool]:
    if not raw:
        return {}
    safe: dict[str, str | int | float | bool] = {}
    for k, v in raw.items():
        if k not in _ALLOWED_METADATA_KEYS:
            continue
        if isinstance(v, (bool, int, float, str)):
            safe[k] = v
    return safe


class AgentTracer:
    """Traces agent pipeline steps and tool invocations using identifiers only."""

    def __init__(self, exporter: TraceExporter | None = None) -> None:
        self.exporter: TraceExporter = exporter or NoopTraceExporter()

    @staticmethod
    def new_trace_id() -> str:
        return uuid.uuid4().hex

    def emit_step(
        self,
        *,
        trace_id: str,
        step_name: str,
        tenant_id: str,
        user_id: str,
        session_id: str,
        domain: str | None = None,
        tool_name: str | None = None,
        status: str = "ok",
        started_at: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AgentSpan:
        duration_ms = (
            round((time.perf_counter() - started_at) * 1000.0, 3)
            if started_at is not None
            else 0.0
        )
        span = AgentSpan(
            trace_id=trace_id,
            span_id=uuid.uuid4().hex[:16],
            step_name=step_name,
            tenant_id=tenant_id,
            user_id=user_id,
            session_id=session_id,
            domain=domain,
            tool_name=tool_name,
            status=status,
            duration_ms=duration_ms,
            metadata=_sanitize_metadata(metadata),
        )
        self.exporter.export(span)
        return span


default_agent_tracer = AgentTracer()

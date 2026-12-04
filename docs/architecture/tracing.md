# Agent Observability & Non-PII Tracing

`backend/app/services/infrastructure/agent_tracing.py` provides identifier-only step and tool tracing for `CoordinatorAgent` and `BankingAIAgent`.

## Privacy Guarantee

`AgentSpan` records only operational identifiers and safe telemetry metadata (`trace_id`, `span_id`, `step_name`, `tenant_id`, `user_id`, `session_id`, `domain`, `tool_name`, `status`, `duration_ms`, and allowlisted metadata keys such as `intent`, `language`, `contains_pii`, `token_count`, `route`, `provider_name`). User prompts, model outputs, account numbers, PANs, national IDs, phone numbers, and customer names are **never** attached to trace spans.

## Default No-Op Exporter

By default (`AGENT_TRACE_EXPORTER=noop`), `AgentTracer` uses `NoopTraceExporter`, producing zero external network traffic or vendor dependencies.

## Pointing to a Real Exporter

To export spans in a banking deployment without modifying business logic:

1. Implement the `TraceExporter` protocol (`export(span: AgentSpan) -> None`) in infrastructure (for example, forwarding `AgentSpan.model_dump()` to an approved OpenTelemetry collector or JSON sink).
2. Configure environment variables:
   - `AGENT_TRACE_EXPORTER=otlp` (or bank collector name)
   - `AGENT_TRACE_ENDPOINT=https://otel-collector.internal:4318/v1/traces`
3. Bind the exporter instance to `AgentTracer(exporter=...)` or `default_agent_tracer.exporter` at application startup (`app/main.py` lifespan).

## Required CI Evaluation Suite

Fixed agent routing, tool-call, guardrail, and redaction checks live in `backend/tests/evals/test_agent_eval_suite.py` (12 cases) and run as a required CI step in `.github/workflows/ci-security-and-tests.yml`.

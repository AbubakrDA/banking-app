import json
import pytest

from app.core.auth import AuthenticatedUser
from app.services.ai.coordinator import CoordinatorAgent
from app.services.banking.service import BankingService
from app.services.infrastructure.agent_tracing import (
    AgentTracer,
    InMemoryTraceExporter,
    NoopTraceExporter,
)


def test_default_tracer_uses_noop_exporter() -> None:
    tracer = AgentTracer()
    assert isinstance(tracer.exporter, NoopTraceExporter)


@pytest.mark.asyncio
async def test_tracing_records_steps_and_tools_with_identifiers_only_no_raw_pii() -> None:
    from app.core.database import get_db
    from app.main import app

    exporter = InMemoryTraceExporter()
    tracer = AgentTracer(exporter=exporter)
    tenant = "tenant_trace_01"
    user = AuthenticatedUser(
        user_id="cust_user_01",
        email="cust_user_01@bank.local",
        role="customer",
        tenant_id=tenant,
    )

    async for db in app.dependency_overrides[get_db]():
        await BankingService.bank_api.seed_dev_data(db, tenant)
        await db.commit()

        await CoordinatorAgent.handle_message(
            db,
            user,
            "What is the transfer policy for account 1000001042 and SSN 123-45-6789?",
            tracer=tracer,
        )
        break

    assert len(exporter.spans) >= 3
    steps = {s.step_name for s in exporter.spans}
    assert "pii_redaction" in steps
    assert "tool_call" in steps
    assert "llm_gateway" in steps

    serialized = json.dumps([s.model_dump() for s in exporter.spans], default=str)
    assert "1000001042" not in serialized
    assert "123-45-6789" not in serialized
    assert "cust_user_01" in serialized
    assert tenant in serialized

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.auth import AuthenticatedUser
from app.core.config import settings
from app.core.security import create_access_token
from app.models.enterprise import AuditLog
from app.services.ai.agent import BankingAIAgent
from app.services.ai.budget import BudgetExceededError, LoopDetectedError, RequestBudgetTracker
from app.services.banking.service import BankingService


def _auth(user_id: str, role: str, tenant_id: str) -> dict[str, str]:
    token = create_access_token(
        subject=user_id,
        tenant_id=tenant_id,
        role=role,
        email=f"{user_id}@bank.local",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_single_request_exceeding_token_budget_is_stopped_and_audited(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_budget_01"
    monkeypatch.setattr(settings, "AGENT_MAX_TOKENS_PER_REQUEST", 50)
    monkeypatch.setattr(settings, "AGENT_MAX_TOKENS_PER_SESSION", 5000)

    long_prompt = "What is my balance? " + ("details " * 80)
    resp = await client.post(
        "/api/v1/chat",
        headers=_auth("cust_budget_1", "customer", tenant),
        json={"message": long_prompt},
    )
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["blocked"] is True
    assert "budget" in body["reply"].lower()
    assert "traceback" not in body["reply"].lower()

    async for db in app.dependency_overrides[get_db]():
        rows = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.tenant_id == tenant,
                    AuditLog.event_type == "AI_BUDGET_STOPPED",
                )
            )
        ).scalars().all()
        assert len(rows) >= 1
        break


@pytest.mark.asyncio
async def test_session_budget_limit_stops_after_accumulation(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant = "tenant_budget_02"
    monkeypatch.setattr(settings, "AGENT_MAX_TOKENS_PER_REQUEST", 500)
    monkeypatch.setattr(settings, "AGENT_MAX_TOKENS_PER_SESSION", 120)

    headers = _auth("cust_budget_2", "customer", tenant)
    r1 = await client.post(
        "/api/v1/chat",
        headers=headers,
        json={"message": "What is my balance? " + ("info " * 40)},
    )
    assert r1.status_code == 200
    assert r1.json()["data"]["blocked"] is False

    r2 = await client.post(
        "/api/v1/chat",
        headers=headers,
        json={"message": "What is my balance? " + ("info " * 40)},
    )
    assert r2.status_code == 200
    assert r2.json()["data"]["blocked"] is True
    assert "session" in r2.json()["data"]["reply"].lower()


@pytest.mark.asyncio
async def test_repeated_identical_tool_call_triggers_loop_protection_and_audit() -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_loop_01"
    user = AuthenticatedUser(
        user_id="cust_user_01",
        email="cust_user_01@bank.local",
        role="customer",
        tenant_id=tenant,
    )

    async for db in app.dependency_overrides[get_db]():
        await BankingService.bank_api.seed_dev_data(db, tenant)
        await db.commit()

        result = await BankingAIAgent.execute_tool_sequence(
            db=db,
            user=user,
            steps=[
                ("get_balances", {}),
                ("get_balances", {}),
                ("get_balances", {}),
                ("get_balances", {}),
            ],
            max_identical_calls=3,
        )
        assert result["stopped"] is True
        assert result["stop_reason"] == "loop_protection"
        assert "repeated" in result["message"].lower() or "loop" in result["message"].lower()

        rows = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.tenant_id == tenant,
                    AuditLog.event_type == "AI_LOOP_STOPPED",
                )
            )
        ).scalars().all()
        assert len(rows) >= 1
        break


@pytest.mark.asyncio
async def test_normal_multistep_request_completes() -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_multistep_01"
    user = AuthenticatedUser(
        user_id="cust_user_01",
        email="cust_user_01@bank.local",
        role="customer",
        tenant_id=tenant,
    )

    async for db in app.dependency_overrides[get_db]():
        await BankingService.bank_api.seed_dev_data(db, tenant)
        await db.commit()

        result = await BankingAIAgent.execute_tool_sequence(
            db=db,
            user=user,
            steps=[
                ("get_balances", {}),
                ("get_recent_transactions", {}),
                ("search_approved_policies", {"query": "transfer fee"}),
            ],
            max_identical_calls=3,
        )
        assert result["stopped"] is False
        assert len(result["results"]) == 3
        break


def test_budget_tracker_raises_expected_errors() -> None:
    tracker = RequestBudgetTracker(
        tenant_id="t1",
        session_id="s1",
        max_request_tokens=40,
        max_session_tokens=100,
        max_identical_tool_calls=2,
    )
    tracker.consume_text("short request")
    with pytest.raises(BudgetExceededError):
        tracker.consume_text("word " * 100)

    tracker.record_tool_call("get_balances", {})
    tracker.record_tool_call("get_balances", {})
    with pytest.raises(LoopDetectedError):
        tracker.record_tool_call("get_balances", {})

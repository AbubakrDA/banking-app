import pytest
from httpx import AsyncClient

from app.core.security import create_access_token
from app.services.ai.agent import BankingAIAgent
from app.services.ai.prompt_guard import PromptGuard
from app.services.banking.service import BankingService
from app.services.privacy.redaction import RedactionService


def _auth(user_id: str, role: str, tenant_id: str) -> dict[str, str]:
    token = create_access_token(
        subject=user_id,
        tenant_id=tenant_id,
        role=role,
        email=f"{user_id}@bank.local",
    )
    return {"Authorization": f"Bearer {token}"}


def test_redaction_covers_all_required_pii_types_with_stable_tokens() -> None:
    svc = RedactionService()
    sample = (
        "Customer Layla Al-Mansoor has account 1000001042, "
        "card 4532-0151-1283-0366, national ID 123-45-6789, "
        "and phone +249-91-234-5678. Repeat account 1000001042."
    )
    res1 = svc.redact(
        sample,
        tenant_id="tenant_a",
        session_id="sess_1",
        user_id="user_1",
        known_names=["Layla Al-Mansoor"],
    )

    assert "1000001042" not in res1.redacted_text
    assert "4532-0151-1283-0366" not in res1.redacted_text
    assert "123-45-6789" not in res1.redacted_text
    assert "+249-91-234-5678" not in res1.redacted_text
    assert "Layla Al-Mansoor" not in res1.redacted_text

    # Stable token within same tenant + session
    assert res1.redacted_text.count("[PII_ACCT_1]") == 2
    res2 = svc.redact(
        "Check account 1000001042 again",
        tenant_id="tenant_a",
        session_id="sess_1",
        user_id="user_1",
    )
    assert "[PII_ACCT_1]" in res2.redacted_text

    # Non-Luhn 16-digit sequence is NOT mislabelled as a card PAN
    non_luhn = svc.redact(
        "Fake card 4532015112830367",
        tenant_id="tenant_b",
        session_id="sess_2",
        user_id="user_2",
    )
    assert "[PII_CARD_" not in non_luhn.redacted_text


def test_detokenization_requires_matching_tenant_user_and_authorization() -> None:
    svc = RedactionService()
    redacted = svc.redact(
        "My national ID is 123-45-6789",
        tenant_id="tenant_a",
        session_id="sess_1",
        user_id="user_1",
    )
    token = next(iter(redacted.tokens))

    # Unauthorized detokenisation must be refused
    with pytest.raises(PermissionError):
        svc.detokenize(
            f"Confirmed {token}",
            tenant_id="tenant_a",
            session_id="sess_1",
            requesting_user_id="user_1",
            authorized=False,
        )

    # Wrong user or wrong tenant cannot detokenise
    with pytest.raises(PermissionError):
        svc.detokenize(
            f"Confirmed {token}",
            tenant_id="tenant_a",
            session_id="sess_1",
            requesting_user_id="other_user",
            authorized=True,
        )

    with pytest.raises(PermissionError):
        svc.detokenize(
            f"Confirmed {token}",
            tenant_id="tenant_other",
            session_id="sess_1",
            requesting_user_id="user_1",
            authorized=True,
        )

    # Authorized caller in same tenant & session succeeds
    restored = svc.detokenize(
        f"Confirmed {token}",
        tenant_id="tenant_a",
        session_id="sess_1",
        requesting_user_id="user_1",
        authorized=True,
    )
    assert "123-45-6789" in restored


def test_output_check_blocks_raw_token_map_values() -> None:
    svc = RedactionService()
    svc.redact(
        "Phone +249-91-234-5678 for Layla Al-Mansoor",
        tenant_id="tenant_a",
        session_id="sess_1",
        user_id="user_1",
        known_names=["Layla Al-Mansoor"],
    )
    raw_values = svc.get_session_raw_values(tenant_id="tenant_a", session_id="sess_1")
    clean, flagged = PromptGuard.filter_output(
        "Calling Layla Al-Mansoor at +249-91-234-5678",
        sensitive_values=raw_values,
    )
    assert flagged is True
    assert "Layla Al-Mansoor" not in clean
    assert "+249-91-234-5678" not in clean


@pytest.mark.asyncio
async def test_model_stub_never_receives_raw_account_number(client: AsyncClient) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_pii_01"
    async for db in app.dependency_overrides[get_db]():
        await BankingService.bank_api.seed_dev_data(db, tenant)
        await db.commit()
        break

    seen_payloads: list[str] = []

    class CapturingProvider:
        provider_name = "capturing-stub"

        async def generate(self, messages: list[dict[str, str]], **kwargs: object) -> str:
            seen_payloads.append(" ".join(m["content"] for m in messages))
            return "Policy requires supervisor approval above threshold."

    orig_provider = BankingAIAgent.provider
    BankingAIAgent.provider = CapturingProvider()
    try:
        resp = await client.post(
            "/api/v1/chat",
            headers=_auth("cust_user_01", "customer", tenant),
            json={
                "message": (
                    "What is the transfer policy for account 1000001042 "
                    "and card 4532-0151-1283-0366?"
                )
            },
        )
    finally:
        BankingAIAgent.provider = orig_provider

    assert resp.status_code == 200
    assert len(seen_payloads) >= 1
    combined = "\n".join(seen_payloads)
    assert "1000001042" not in combined
    assert "4532-0151-1283-0366" not in combined
    assert "[PII_ACCT_" in combined
    assert "[PII_CARD_" in combined

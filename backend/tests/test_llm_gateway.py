import pytest

from app.core.config import settings
from app.services.ai.llm_gateway import ExternalStubProvider, LLMGateway, SelfHostedStubProvider
from app.services.privacy.redaction import RedactionService


def test_enable_external_llm_defaults_to_false() -> None:
    assert settings.ENABLE_EXTERNAL_LLM is False


@pytest.mark.asyncio
async def test_sensitive_request_always_routes_to_self_hosted_even_when_flag_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ENABLE_EXTERNAL_LLM", True)
    redactor = RedactionService()
    redaction_res = redactor.redact(
        "What is the policy for account 1000001042?",
        tenant_id="t1",
        session_id="s1",
        user_id="u1",
    )
    assert redaction_res.contains_pii is True

    gw = LLMGateway(
        self_hosted_provider=SelfHostedStubProvider(),
        external_provider=ExternalStubProvider(),
    )
    route_res = await gw.route_and_generate(
        messages=[{"role": "user", "content": redaction_res.redacted_text}],
        redaction_result=redaction_res,
    )
    assert route_res.provider_name == "self_hosted"
    assert route_res.route == "self_hosted"


@pytest.mark.asyncio
async def test_non_sensitive_request_routes_to_external_only_when_flag_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redactor = RedactionService()
    redaction_res = redactor.redact(
        "What are the general branch opening hours?",
        tenant_id="t1",
        session_id="s2",
        user_id="u1",
    )
    assert redaction_res.contains_pii is False

    gw = LLMGateway(
        self_hosted_provider=SelfHostedStubProvider(),
        external_provider=ExternalStubProvider(),
    )

    # Flag OFF -> self-hosted / stub provider
    monkeypatch.setattr(settings, "ENABLE_EXTERNAL_LLM", False)
    off_res = await gw.route_and_generate(
        messages=[{"role": "user", "content": redaction_res.redacted_text}],
        redaction_result=redaction_res,
    )
    assert off_res.provider_name == "self_hosted"
    assert off_res.route == "self_hosted"

    # Flag ON -> external stub provider
    monkeypatch.setattr(settings, "ENABLE_EXTERNAL_LLM", True)
    on_res = await gw.route_and_generate(
        messages=[{"role": "user", "content": redaction_res.redacted_text}],
        redaction_result=redaction_res,
    )
    assert on_res.provider_name == "external_stub"
    assert on_res.route == "external"

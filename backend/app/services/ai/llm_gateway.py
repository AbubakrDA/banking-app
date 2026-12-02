from dataclasses import dataclass
from typing import Any, Literal

from app.core.config import settings
from app.services.ai.provider import LLMProvider
from app.services.privacy.redaction import RedactionResult

RouteKind = Literal["self_hosted", "external"]


class SelfHostedStubProvider:
    """Self-hosted model stub used for all sensitive and default requests."""

    provider_name = "self_hosted"

    async def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        last_user = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        return f"[SelfHostedLLM] Grounded response generated ({len(last_user)} chars)."


class ExternalStubProvider:
    """Stub placeholder for external reasoning (enabled only when ENABLE_EXTERNAL_LLM=True and non-sensitive)."""

    provider_name = "external_stub"

    async def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        last_user = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        return f"[ExternalStubLLM] Non-sensitive reasoning response generated ({len(last_user)} chars)."


@dataclass(frozen=True)
class GatewayResponse:
    content: str
    provider_name: str
    route: RouteKind


class LLMGateway:
    """
    Hybrid LLM gateway routing sensitive requests strictly to self-hosted models
    and non-sensitive requests to external stubs only when ENABLE_EXTERNAL_LLM is True.
    """

    def __init__(
        self,
        *,
        self_hosted_provider: LLMProvider | None = None,
        external_provider: LLMProvider | None = None,
    ) -> None:
        self.self_hosted_provider: LLMProvider = self_hosted_provider or SelfHostedStubProvider()
        self.external_provider: LLMProvider = external_provider or ExternalStubProvider()

    @staticmethod
    def is_sensitive(redaction_result: RedactionResult | None) -> bool:
        if redaction_result is None:
            return True  # Fail-closed to self-hosted if redaction metadata is absent
        return bool(redaction_result.contains_pii or len(redaction_result.tokens) > 0)

    def select_route(
        self,
        *,
        redaction_result: RedactionResult | None,
        enable_external_llm: bool | None = None,
    ) -> tuple[RouteKind, LLMProvider]:
        if self.is_sensitive(redaction_result):
            return "self_hosted", self.self_hosted_provider

        flag_enabled = (
            settings.ENABLE_EXTERNAL_LLM
            if enable_external_llm is None
            else enable_external_llm
        )
        if flag_enabled:
            return "external", self.external_provider
        return "self_hosted", self.self_hosted_provider

    async def route_and_generate(
        self,
        *,
        messages: list[dict[str, str]],
        redaction_result: RedactionResult | None,
        enable_external_llm: bool | None = None,
        **kwargs: Any,
    ) -> GatewayResponse:
        route, provider = self.select_route(
            redaction_result=redaction_result,
            enable_external_llm=enable_external_llm,
        )
        content = await provider.generate(messages, **kwargs)
        return GatewayResponse(
            content=content,
            provider_name=provider.provider_name,
            route=route,
        )


default_llm_gateway = LLMGateway()

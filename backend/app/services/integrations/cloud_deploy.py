from typing import Any, Protocol, runtime_checkable


class CloudDeployNotConfiguredError(Exception):
    """Raised when cloud deployment is invoked before a bank cloud provider is configured."""


@runtime_checkable
class CloudDeployProvider(Protocol):
    """Pluggable interface for cloud deployment; no vendor SDK or credentials embedded."""

    provider_name: str

    async def deploy(self, *, tenant_id: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
        ...


class StubCloudDeployProvider:
    """Default stub cloud deployment provider returning a clear 'not configured' error."""

    provider_name = "stub"

    async def deploy(self, *, tenant_id: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
        raise CloudDeployNotConfiguredError("Cloud deployment is not configured yet.")

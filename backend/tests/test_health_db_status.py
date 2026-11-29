from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Request
from httpx import AsyncClient

from app.api.v1.endpoints.health import health_check


@pytest.mark.asyncio
async def test_health_reports_sqlite_on_sqlite_engine(client: AsyncClient) -> None:
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    details = res.json()["data"]["components"]["database"]["details"]
    assert "SQLite" in details


@pytest.mark.asyncio
async def test_health_reports_postgresql_on_postgresql_engine() -> None:
    mock_bind = MagicMock()
    mock_bind.dialect.name = "postgresql"
    mock_db = MagicMock()
    mock_db.execute = AsyncMock(return_value=None)
    mock_db.get_bind.return_value = mock_bind

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/health",
        "headers": [],
    }
    request = Request(scope)
    response = await health_check(request=request, db=mock_db)
    details = response.data.components["database"].details
    assert "PostgreSQL" in details

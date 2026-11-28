from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient

from app.core.database import db_manager
from app.core.redis import redis_manager


async def test_health_live_returns_ok_and_request_id(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] == {"status": "ok"}
    assert body["meta"]["request_id"] == response.headers["X-Request-ID"]


async def test_health_ready_returns_503_when_dependencies_unconfigured(
    client: AsyncClient,
) -> None:
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["data"]["status"] == "degraded"
    assert body["data"]["dependencies"]["database"]["status"] == "unconfigured"
    assert body["data"]["dependencies"]["redis"]["status"] == "unconfigured"


async def test_health_ready_returns_200_when_postgis_and_redis_healthy(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        db_manager,
        "check_health",
        AsyncMock(return_value={"status": "ok", "postgis": "3.4.2"}),
    )
    monkeypatch.setattr(
        redis_manager,
        "check_health",
        AsyncMock(return_value={"status": "ok"}),
    )
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ok"
    assert body["data"]["dependencies"]["database"]["postgis"] == "3.4.2"


async def test_not_found_uses_standard_error_envelope(client: AsyncClient) -> None:
    response = await client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]

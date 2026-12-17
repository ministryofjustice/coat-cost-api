# tests for the API key check. Rewrite these when auth moves to JWT

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.auth import require_api_key
from app.core.config import settings

VALID_KEY = settings.api_key.get_secret_value()


@pytest_asyncio.fixture
async def auth_client() -> AsyncIterator[AsyncClient]:
    """A throwaway app with one protected route, so the auth logic
    can be tested on its own without touching Athena/AWS"""
    app = FastAPI()

    @app.get("/protected", dependencies=[Depends(require_api_key)])
    async def protected() -> dict[str, bool]:
        return {"ok": True}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_require_api_key_rejects_missing_header(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/protected")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_require_api_key_rejects_wrong_key(auth_client: AsyncClient) -> None:
    response = await auth_client.get(
        "/protected", headers={"Authorization": "Bearer not-the-right-key"}
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_require_api_key_accepts_valid_key(auth_client: AsyncClient) -> None:
    response = await auth_client.get(
        "/protected", headers={"Authorization": f"Bearer {VALID_KEY}"}
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_require_api_key_rejects_non_bearer_scheme(auth_client: AsyncClient) -> None:
    response = await auth_client.get(
        "/protected", headers={"Authorization": f"Basic {VALID_KEY}"}
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_require_api_key_401_includes_www_authenticate_header(
    auth_client: AsyncClient,
) -> None:
    response = await auth_client.get("/protected")
    assert response.headers["www-authenticate"] == "Bearer"
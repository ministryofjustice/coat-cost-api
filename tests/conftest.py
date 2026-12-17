import os

os.environ.setdefault("API_KEY", "test-api-key-not-a-real-secret-000000")

from collections.abc import AsyncIterator  # noqa: E402
from unittest.mock import AsyncMock  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.athena import get_athena_service  # noqa: E402


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """calls the app in process, so no server or network is needed."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {os.environ['API_KEY']}"}


@pytest.fixture
def fake_athena() -> AsyncMock:
    """Replaces AthenaService for the request."""
    fake = AsyncMock()
    app.dependency_overrides[get_athena_service] = lambda: fake
    return fake
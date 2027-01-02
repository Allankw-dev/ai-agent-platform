"""Guards every request has, before any route runs: a size limit, a per-person rate limit, and
response headers that stop browsers from caching or reinterpreting what the API sends."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_token_verifier
from app.core.config import get_settings
from app.core.rate_limit import RateDecision, get_rate_limiter
from app.core.security import TokenVerifier
from app.main import app
from tests.auth_helpers import AUDIENCE, ISSUER, StaticKeys, make_token, new_key


class Limiter:
    """Says yes until `allowed` is set to False, and remembers whom it counted."""

    def __init__(self) -> None:
        self.allowed = True
        self.names: list[str] = []

    async def hit(self, name: str, limit: int) -> RateDecision:
        self.names.append(name)
        return RateDecision(self.allowed, limit, limit - 1 if self.allowed else 0, 17)


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def limiter() -> Limiter:
    fake = Limiter()
    app.dependency_overrides[get_rate_limiter] = lambda: fake
    return fake


@pytest.fixture
def token() -> str:
    key = new_key()
    app.dependency_overrides[get_token_verifier] = lambda: TokenVerifier(
        StaticKeys(key), issuer=ISSUER, audience=AUDIENCE
    )
    return make_token(key)


# ---------- how many requests one person may make ----------


async def test_a_signed_in_person_over_the_limit_is_told_to_wait(
    client: AsyncClient, limiter: Limiter, token: str
) -> None:
    limiter.allowed = False
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert response.headers["retry-after"] == "17"
    # Counted per person, by the account the token names, at the configured limit.
    assert len(limiter.names) == 1 and limiter.names[0].startswith("user:")


async def test_no_token_is_refused_before_anything_is_counted(
    client: AsyncClient, limiter: Limiter, token: str
) -> None:
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert limiter.names == []


async def test_a_bad_token_is_refused_before_anything_is_counted(
    client: AsyncClient, limiter: Limiter, token: str
) -> None:
    response = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer nonsense"})
    assert response.status_code == 401
    assert limiter.names == []


def test_the_limit_has_a_sane_default() -> None:
    assert 120 <= get_settings().user_rate_limit_per_minute <= 1200


# ---------- how big a request may be ----------


async def test_a_request_that_says_it_is_too_big_is_refused_unread(client: AsyncClient) -> None:
    limit = get_settings().max_request_body_bytes
    response = await client.post(
        "/api/v1/organizations",
        content=b"x" * (limit + 1),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


async def test_a_request_that_hides_its_size_is_stopped_at_the_limit(client: AsyncClient) -> None:
    limit = get_settings().max_request_body_bytes

    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(limit // 65_536 + 2):
            yield b"x" * 65_536

    response = await client.post(
        "/api/v1/organizations", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


async def test_a_request_under_the_limit_reaches_the_route(client: AsyncClient, token: str) -> None:
    response = await client.post("/api/v1/organizations", json={"name": "x" * 1000})
    assert response.status_code == 401  # it got as far as asking who is calling


def test_the_size_limit_leaves_room_for_the_largest_agent() -> None:
    assert 256 * 1024 <= get_settings().max_request_body_bytes <= 4 * 1024 * 1024


# ---------- what every answer says to the browser ----------


async def test_every_answer_tells_browsers_not_to_store_or_reinterpret_it(
    client: AsyncClient,
) -> None:
    for response in (
        await client.get("/api/v1/health/ready"),
        await client.get("/api/v1/auth/me"),
        await client.get("/api/v1/nope"),
    ):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        # No other site may load an answer through <img> or <script> (found by OWASP ZAP). The web
        # app's own calls are CORS requests, which this header does not touch.
        assert response.headers["cross-origin-resource-policy"] == "same-origin"


async def test_a_refused_big_request_can_still_be_read_by_the_web_app(client: AsyncClient) -> None:
    """Without the CORS header the browser hides the answer, and the app shows "could not reach"."""
    response = await client.post(
        "/api/v1/organizations",
        content=b"x" * (get_settings().max_request_body_bytes + 1),
        headers={"Origin": "http://localhost:3000", "Content-Type": "application/json"},
    )
    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"

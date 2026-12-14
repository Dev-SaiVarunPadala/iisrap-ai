import asyncio

import httpx

from app.main import create_app


def request(method: str, tmp_path) -> httpx.Response:
    async def send() -> httpx.Response:
        app = create_app(tmp_path / "iisrap.sqlite3")
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.request(method, "/api/health")

    return asyncio.run(send())


def test_health_contract(tmp_path):
    response = request("GET", tmp_path)
    assert response.status_code == 200
    assert response.json() == {"service": "iisrap-api", "status": "ok"}
    assert response.headers["cache-control"] == "no-store"


def test_health_is_read_only(tmp_path):
    assert request("POST", tmp_path).status_code == 405

import httpx

from fastapi.responses import JSONResponse

from .config import settings


class CoreClient:
    """Single async httpx client for all DRF calls. 10s timeout: a slow core
    must never hang the edge service."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    async def get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=settings.core_api_url, timeout=10.0
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()


core = CoreClient()


async def forward(method: str, path: str, auth_header: str | None, body: dict | None = None):
    """Forward to DRF, passing DRF's status + JSON back through.
    502 when the core service is unreachable."""
    client = await core.get_client()
    headers = {"Authorization": auth_header} if auth_header else {}
    try:
        r = await client.request(method, path, headers=headers, json=body)
    except httpx.RequestError:
        return JSONResponse(status_code=502, content={"detail": "Core API unavailable"})
    return JSONResponse(status_code=r.status_code, content=r.json())
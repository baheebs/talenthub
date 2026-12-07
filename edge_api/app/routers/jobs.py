"""BFF proxy: client calls FastAPI; FastAPI forwards to DRF with the same token."""

import httpx
from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse

from ..auth import optional_user
from ..proxy import core

router = APIRouter(prefix="/api/v1", tags=["BFF proxy → DRF"])


async def _forward(method: str, path: str, auth_header: str | None, body: dict | None = None):
    client = await core.get_client()
    headers = {"Authorization": auth_header} if auth_header else {}
    try:
        r = await client.request(method, path, headers=headers, json=body)
    except httpx.RequestError:
        return JSONResponse(status_code=502, content={"detail": "Core API unavailable"})
    return JSONResponse(status_code=r.status_code, content=r.json())


@router.get("/jobs")
async def list_jobs(
    claims: dict | None = Depends(optional_user),
    authorization: str | None = Header(default=None),
):
    """Anonymous allowed (DRF serves active jobs to everyone); token upgrades the view."""
    return await _forward("GET", "/api/jobs/jobs/", authorization)


@router.post("/jobs")
async def create_job(
    claims: dict | None = Depends(optional_user),
    authorization: str | None = Header(default=None),
    body: dict = {},
):
    if claims is None:
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await _forward("POST", "/api/jobs/jobs/", authorization, body)


@router.get("/applications")
async def list_my_applications(
    claims: dict | None = Depends(optional_user),
    authorization: str | None = Header(default=None),
):
    if claims is None:
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await _forward("GET", "/api/applications/applications/", authorization)


@router.post("/applications")
async def create_application(
    claims: dict | None = Depends(optional_user),
    authorization: str | None = Header(default=None),
    body: dict = {},
):
    if claims is None:
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await _forward("POST", "/api/applications/applications/", authorization, body)


@router.patch("/applications/{application_id}")
async def transition_application(
    application_id: int,
    claims: dict | None = Depends(optional_user),
    authorization: str | None = Header(default=None),
    body: dict = {},
):
    """State machine through the BFF: RBAC + illegal-move 400s pass through from DRF."""
    if claims is None:
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await _forward(
        "PATCH", f"/api/applications/applications/{application_id}/", authorization, body
    )
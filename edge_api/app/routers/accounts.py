"""BFF proxy for the accounts surface — the client never talks to :8000 directly."""

from fastapi import APIRouter, Depends, Header

from ..auth import optional_user
from ..proxy import forward

router = APIRouter(prefix="/api/v1/auth", tags=["auth BFF proxy → DRF"])


@router.post("/register")
async def register(
    claims: dict | None = Depends(optional_user),
    body: dict = {},
):
    return await forward("POST", "/api/accounts/register/", None, body)


@router.post("/token")
async def obtain_token(
    claims: dict | None = Depends(optional_user),
    body: dict = {},
):
    return await forward("POST", "/api/accounts/auth/token/", None, body)


@router.post("/token/refresh")
async def refresh_token(
    claims: dict | None = Depends(optional_user),
    body: dict = {},
):
    return await forward("POST", "/api/accounts/auth/token/refresh/", None, body)


@router.post("/forgot-password")
async def forgot_password(
    claims: dict | None = Depends(optional_user),
    body: dict = {},
):
    return await forward("POST", "/api/accounts/forgot-password/", None, body)


@router.post("/reset-password")
async def reset_password(
    claims: dict | None = Depends(optional_user),
    body: dict = {},
):
    return await forward("POST", "/api/accounts/reset-password/", None, body)


@router.post("/company")
async def create_company(
    claims: dict | None = Depends(optional_user),
    authorization: str | None = Header(default=None),
):
    if claims is None:
        from fastapi import status
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await forward("POST", "/api/accounts/company/", authorization, {})


@router.get("/me")
async def me(
    claims: dict | None = Depends(optional_user),
    authorization: str | None = Header(default=None),
):
    if claims is None:
        from fastapi import status
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await forward("GET", "/api/accounts/me/", authorization)


@router.post("/change-password")
async def change_password(
    claims: dict | None = Depends(optional_user),
    authorization: str | None = Header(default=None),
    body: dict = {},
):
    if claims is None:
        from fastapi import status
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await forward("POST", "/api/accounts/change-password/", authorization, body)
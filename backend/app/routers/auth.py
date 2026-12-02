from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import get_settings

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class AuthCredentialsRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class TokenSessionResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict


def _supabase_auth_config() -> tuple[str, dict[str, str]]:
    settings = get_settings()
    base_url = settings.supabase_url.rstrip("/")
    if not base_url or not settings.supabase_anon_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SUPABASE_URL and SUPABASE_ANON_KEY must be configured.",
        )
    return base_url, {
        "apikey": settings.supabase_anon_key,
        "Content-Type": "application/json",
    }


@router.post(
    "/signup", response_model=TokenSessionResponse, status_code=status.HTTP_201_CREATED
)
async def sign_up(payload: AuthCredentialsRequest):
    base_url, headers = _supabase_auth_config()
    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.post(
            f"{base_url}/auth/v1/signup",
            headers=headers,
            json={"email": payload.email, "password": payload.password},
        )
    data = res.json()
    if res.status_code >= 400:
        raise HTTPException(
            status_code=res.status_code,
            detail=data.get("msg")
            or data.get("error_description")
            or "Sign-up failed.",
        )
    if not data.get("access_token"):
        raise HTTPException(
            status_code=status.HTTP_202_ACCEPTED,
            detail="Account created. Confirm your email address before signing in.",
        )
    return TokenSessionResponse(
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        token_type=data.get("token_type", "bearer"),
        expires_in=data.get("expires_in", 3600),
        user=data.get("user", {}),
    )


@router.post("/login", response_model=TokenSessionResponse)
async def sign_in(payload: AuthCredentialsRequest):
    base_url, headers = _supabase_auth_config()
    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.post(
            f"{base_url}/auth/v1/token?grant_type=password",
            headers=headers,
            json={"email": payload.email, "password": payload.password},
        )
    data = res.json()
    if res.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=data.get("error_description")
            or data.get("msg")
            or "Invalid email or password.",
        )
    return TokenSessionResponse(
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        token_type=data.get("token_type", "bearer"),
        expires_in=data.get("expires_in", 3600),
        user=data.get("user", {}),
    )


@router.post("/refresh", response_model=TokenSessionResponse)
async def refresh_session(payload: RefreshTokenRequest):
    base_url, headers = _supabase_auth_config()
    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.post(
            f"{base_url}/auth/v1/token?grant_type=refresh_token",
            headers=headers,
            json={"refresh_token": payload.refresh_token},
        )
    data = res.json()
    if res.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=data.get("error_description") or "Refresh token invalid or expired.",
        )
    return TokenSessionResponse(
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        token_type=data.get("token_type", "bearer"),
        expires_in=data.get("expires_in", 3600),
        user=data.get("user", {}),
    )


@router.get("/oauth/{provider}")
def get_oauth_authorize_url(
    provider: str,
    redirect_to: str = Query(default="http://localhost:5173/auth/callback"),
):
    base_url, _ = _supabase_auth_config()
    allowed = {"google", "github"}
    if provider.lower() not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported OAuth provider '{provider}'. Allowed: {sorted(allowed)}",
        )
    query = urlencode({"provider": provider.lower(), "redirect_to": redirect_to})
    return {"url": f"{base_url}/auth/v1/authorize?{query}"}


@router.get("/me", response_model=AuthenticatedUser)
def read_authenticated_profile(
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return current_user

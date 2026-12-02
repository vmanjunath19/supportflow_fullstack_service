from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from pydantic import BaseModel

from app.core.config import get_settings

bearer_scheme = HTTPBearer(auto_error=False)
_jwks_client: PyJWKClient | None = None


def _get_jwks_client(supabase_url: str) -> PyJWKClient | None:
    global _jwks_client
    clean_url = supabase_url.rstrip("/")
    if not clean_url:
        return None
    if _jwks_client is None:
        _jwks_client = PyJWKClient(f"{clean_url}/auth/v1/.well-known/jwks.json")
    return _jwks_client


class AuthenticatedUser(BaseModel):
    id: str
    email: str | None = None
    role: str = "authenticated"
    app_metadata: dict[str, Any] = {}
    user_metadata: dict[str, Any] = {}

    @property
    def app_role(self) -> str:
        raw = self.app_metadata.get("role")
        if raw in ("admin", "agent"):
            return str(raw)
        return "customer"

    @property
    def is_admin(self) -> bool:
        return self.app_role == "admin"

    @property
    def is_support_staff(self) -> bool:
        return self.app_role in ("agent", "admin")

    @property
    def assigned_team_ids(self) -> set[str]:
        raw_teams = self.app_metadata.get("team_ids") or []
        if isinstance(raw_teams, list):
            return {str(tid) for tid in raw_teams if tid}
        return set()


def decode_supabase_jwt(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg", "HS256")

        if alg in ("RS256", "ES256"):
            jwks = _get_jwks_client(settings.supabase_url)
            if jwks is not None:
                signing_key = jwks.get_signing_key_from_jwt(token).key
                return jwt.decode(
                    token,
                    signing_key,
                    algorithms=[alg],
                    audience=settings.supabase_jwt_audience,
                )

        if not settings.supabase_jwt_secret:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="SUPABASE_JWT_SECRET is not configured on the server.",
            )

        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience=settings.supabase_jwt_audience,
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired. Refresh your session.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid authentication token: {exc}",
        ) from exc


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedUser:
    # 1. Prefer user identity already validated and attached by SupabaseJWTMiddleware
    state_user = getattr(request.state, "user", None)
    if isinstance(state_user, AuthenticatedUser):
        return state_user

    # 2. Fallback if a route/test is invoked directly without middleware
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authorization token.",
            headers={"WWW-Authenticate": 'Bearer realm="SupportFlow"'},
        )

    claims = decode_supabase_jwt(credentials.credentials)
    user = AuthenticatedUser(
        id=claims["sub"],
        email=claims.get("email"),
        role=claims.get("role", "authenticated"),
        app_metadata=claims.get("app_metadata") or {},
        user_metadata=claims.get("user_metadata") or {},
    )
    request.state.user = user
    return user

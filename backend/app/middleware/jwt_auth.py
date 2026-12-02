from contextvars import ContextVar

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.auth import AuthenticatedUser, decode_supabase_jwt

current_user_var: ContextVar[AuthenticatedUser | None] = ContextVar(
    "current_user", default=None
)

PUBLIC_EXACT_PATHS: set[str] = {
    "/",
    "/health",
    "/api/health",
    "/api/v1/health",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/api/auth/signup",
    "/api/auth/login",
    "/api/auth/refresh",
}

PUBLIC_PREFIX_PATHS: tuple[str, ...] = (
    "/api/auth/oauth/",
    "/api/v1/webhooks/",
)


def _is_public_path(path: str) -> bool:
    if path in PUBLIC_EXACT_PATHS:
        return True
    return any(path.startswith(prefix) for prefix in PUBLIC_PREFIX_PATHS)


def _unauthorized_response(detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": detail},
        headers={"WWW-Authenticate": 'Bearer realm="SupportFlow"'},
    )


class SupabaseJWTMiddleware(BaseHTTPMiddleware):
    """
    Validates Supabase JWT signatures, expiration, and claims on protected routes,
    attaching `AuthenticatedUser` to `request.state.user` and `current_user_var`.
    """

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS" or _is_public_path(request.url.path):
            request.state.user = None
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "").strip()
        if not auth_header:
            return _unauthorized_response("Missing Authorization header.")

        scheme, _, token = auth_header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return _unauthorized_response(
                "Invalid Authorization header format. Expected 'Bearer <token>'."
            )

        try:
            claims = decode_supabase_jwt(token.strip())
        except HTTPException as exc:
            if exc.status_code == status.HTTP_401_UNAUTHORIZED:
                return _unauthorized_response(str(exc.detail))
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
            )

        sub = claims.get("sub")
        if not sub:
            return _unauthorized_response(
                "Token payload missing subject ('sub') claim."
            )

        user = AuthenticatedUser(
            id=sub,
            email=claims.get("email"),
            role=claims.get("role", "authenticated"),
            app_metadata=claims.get("app_metadata") or {},
            user_metadata=claims.get("user_metadata") or {},
        )

        request.state.user = user
        request.state.access_token = token.strip()
        ctx_token = current_user_var.set(user)

        try:
            return await call_next(request)
        finally:
            current_user_var.reset(ctx_token)

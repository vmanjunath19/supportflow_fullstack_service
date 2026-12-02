from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from supabase import Client, create_client

from app.core.auth import AuthenticatedUser, bearer_scheme, get_current_user
from app.core.config import get_settings


def get_rls_supabase_client(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> tuple[Client, AuthenticatedUser]:
    settings = get_settings()
    if not settings.supabase_anon_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SUPABASE_ANON_KEY is required for RLS-scoped requests.",
        )

    client = create_client(settings.supabase_url, settings.supabase_anon_key)
    if credentials and credentials.credentials:
        client.postgrest.auth(credentials.credentials)
    return client, current_user


def get_service_role_client() -> Client:
    """For background workers (SLA escalation & webhook retry) only."""
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_service_role_key)

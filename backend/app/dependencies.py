from fastapi import Depends
from supabase import Client

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import get_settings
from app.core.supabase_user_client import (
    get_rls_supabase_client,
    get_service_role_client,
)
from app.repositories.postgres import PostgresAuthenticatedTicketRepository
from app.repositories.supabase import SupabaseTicketRepository


def get_user_ticket_repository(
    rls_ctx: tuple[Client, AuthenticatedUser] = Depends(get_rls_supabase_client),
) -> tuple[SupabaseTicketRepository, AuthenticatedUser]:
    client, current_user = rls_ctx
    return SupabaseTicketRepository(client=client), current_user


def get_worker_ticket_repository() -> SupabaseTicketRepository:
    return SupabaseTicketRepository(client=get_service_role_client())


def get_authenticated_ticket_repository(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PostgresAuthenticatedTicketRepository:
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured in .env; cannot open pooled PostgreSQL repository."
        )
    return PostgresAuthenticatedTicketRepository(current_user=current_user)

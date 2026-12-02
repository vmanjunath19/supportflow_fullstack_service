import json
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any
from uuid import UUID

from psycopg import errors as pg_errors
from psycopg.rows import dict_row

from app.core.auth import AuthenticatedUser
from app.core.database import authenticated_connection, system_connection
from app.core.rbac import assert_can_modify_ticket, assert_can_view_ticket
from app.repositories.exceptions import (
    RepositoryConflictError,
    RepositoryPermissionError,
    RepositoryValidationError,
    TicketNotFoundError,
)

PRIORITY_SLA_HOURS: dict[str, int] = {
    "Urgent": 1,
    "High": 4,
    "Medium": 24,
    "Low": 72,
}


def _unwrap_value(val: Any) -> Any:
    if isinstance(val, Enum):
        return val.value
    return val


def _normalize_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for key, val in row.items():
        if isinstance(val, UUID):
            normalized[key] = str(val)
        else:
            normalized[key] = val
    return normalized


class PostgresAuthenticatedTicketRepository:
    """
    Executes authenticated CRUD queries directly against PostgreSQL over the
    pooled connection with per-transaction JWT session propagation (`auth.uid()`)
    and strict RBAC / queue tenant isolation.
    """

    def __init__(self, current_user: AuthenticatedUser) -> None:
        self.current_user = current_user

    async def list_tickets(
        self,
        *,
        requester_email: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        where_clauses: list[str] = []
        params: list[Any] = []

        # Defense-in-depth RBAC filter paired with PostgreSQL RLS
        if not self.current_user.is_admin:
            if self.current_user.app_role == "agent":
                team_ids = list(self.current_user.assigned_team_ids)
                if team_ids:
                    where_clauses.append(
                        "(requester_id = %s::uuid OR team_id IS NULL OR team_id::text = ANY(%s))"
                    )
                    params.extend([self.current_user.id, team_ids])
                else:
                    where_clauses.append("(requester_id = %s::uuid OR team_id IS NULL)")
                    params.append(self.current_user.id)
            else:
                where_clauses.append("requester_id = %s::uuid")
                params.append(self.current_user.id)

        if requester_email:
            where_clauses.append("LOWER(requester_email) = LOWER(%s)")
            params.append(requester_email.strip())

        if status:
            where_clauses.append("status = %s")
            params.append(_unwrap_value(status))

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        async with authenticated_connection(self.current_user) as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    f"SELECT COUNT(*) AS total FROM public.tickets {where_sql};",
                    params,
                )
                count_row = await cur.fetchone()
                total = int(count_row["total"]) if count_row else 0

                await cur.execute(
                    f"""
                    SELECT
                        id, ticket_number, title, description, category,
                        priority, status, requester_id, requester_email,
                        team_id, sla_policy_id, resolution_notes,
                        sla_due_at, resolved_at, created_at, updated_at
                    FROM public.tickets
                    {where_sql}
                    ORDER BY created_at DESC
                    LIMIT %s OFFSET %s;
                    """,
                    [*params, limit, offset],
                )
                rows = await cur.fetchall()

        return [_normalize_row(r) for r in rows], total

    async def get_ticket_by_id(self, ticket_id: str) -> dict[str, Any] | None:
        try:
            UUID(ticket_id)
        except ValueError:
            return None

        async with authenticated_connection(self.current_user) as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT
                        id, ticket_number, title, description, category,
                        priority, status, requester_id, requester_email,
                        team_id, sla_policy_id, resolution_notes,
                        sla_due_at, resolved_at, created_at, updated_at
                    FROM public.tickets
                    WHERE id = %s::uuid;
                    """,
                    (ticket_id,),
                )
                row = await cur.fetchone()

        if row:
            normalized = _normalize_row(row)
            assert_can_view_ticket(self.current_user, normalized)
            return normalized

        # Check whether the ticket exists in another user's tenant/queue so we return 403 Forbidden
        async with system_connection() as sys_conn:
            async with sys_conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    "SELECT id, requester_id, team_id FROM public.tickets WHERE id = %s::uuid;",
                    (ticket_id,),
                )
                hidden_row = await cur.fetchone()

        if hidden_row:
            assert_can_view_ticket(self.current_user, _normalize_row(hidden_row))
            raise RepositoryPermissionError(
                "Access denied: you do not have permission to view this ticket."
            )

        return None

    async def get_ticket_events(self, ticket_id: str) -> list[dict[str, Any]]:
        try:
            UUID(ticket_id)
        except ValueError:
            return []

        async with authenticated_connection(self.current_user) as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT
                        id, ticket_id, actor, event_type,
                        previous_state, new_state, metadata, created_at
                    FROM public.ticket_events
                    WHERE ticket_id = %s::uuid
                    ORDER BY created_at ASC;
                    """,
                    (ticket_id,),
                )
                rows = await cur.fetchall()

        return [_normalize_row(r) for r in rows]

    async def create_ticket(
        self,
        *,
        title: str,
        description: str,
        category: str,
        priority: str,
        requester_email: str,
        actor: str | None = None,
    ) -> dict[str, Any]:
        category_val = str(_unwrap_value(category))
        priority_val = str(_unwrap_value(priority))
        sla_hours = PRIORITY_SLA_HOURS.get(priority_val, 24)
        sla_due_at = datetime.now(UTC) + timedelta(hours=sla_hours)
        effective_actor = actor or self.current_user.email or self.current_user.id

        try:
            async with authenticated_connection(self.current_user) as conn:
                async with conn.cursor(row_factory=dict_row) as cur:
                    await cur.execute(
                        """
                        INSERT INTO public.tickets (
                            title,
                            description,
                            category,
                            priority,
                            status,
                            requester_id,
                            requester_email,
                            sla_due_at
                        )
                        VALUES (%s, %s, %s, %s, 'New', %s::uuid, %s, %s)
                        RETURNING
                            id, ticket_number, title, description, category,
                            priority, status, requester_id, requester_email,
                            team_id, sla_policy_id, resolution_notes,
                            sla_due_at, resolved_at, created_at, updated_at;
                        """,
                        (
                            title,
                            description,
                            category_val,
                            priority_val,
                            self.current_user.id,
                            requester_email,
                            sla_due_at,
                        ),
                    )
                    created = await cur.fetchone()
                    if not created:
                        raise RepositoryPermissionError(
                            "Ticket insertion was blocked by RLS."
                        )

                    await cur.execute(
                        """
                        INSERT INTO public.ticket_events (
                            ticket_id,
                            actor,
                            event_type,
                            previous_state,
                            new_state,
                            metadata
                        )
                        VALUES (%s::uuid, %s, 'CREATED', NULL, 'New', %s::jsonb);
                        """,
                        (
                            str(created["id"]),
                            effective_actor,
                            json.dumps(
                                {"priority": priority_val, "category": category_val}
                            ),
                        ),
                    )

            return _normalize_row(created)
        except pg_errors.InsufficientPrivilege as exc:
            raise RepositoryPermissionError(
                "Row-level security policy denied ticket creation."
            ) from exc
        except (pg_errors.CheckViolation, pg_errors.ForeignKeyViolation) as exc:
            raise RepositoryValidationError(
                f"Database schema constraint violation: {exc.diag.message_primary}"
            ) from exc
        except pg_errors.UniqueViolation as exc:
            raise RepositoryConflictError(
                f"Duplicate ticket record: {exc.diag.message_primary}"
            ) from exc

    async def update_ticket(
        self,
        ticket_id: str,
        *,
        updates: dict[str, Any],
        actor: str | None = None,
    ) -> dict[str, Any]:
        try:
            UUID(ticket_id)
        except ValueError as exc:
            raise TicketNotFoundError(f"Invalid ticket ID: {ticket_id}") from exc

        effective_actor = actor or self.current_user.email or self.current_user.id

        try:
            async with authenticated_connection(self.current_user) as conn:
                async with conn.cursor(row_factory=dict_row) as cur:
                    await cur.execute(
                        """
                        SELECT id, requester_id, status, priority, team_id, resolved_at
                        FROM public.tickets
                        WHERE id = %s::uuid
                        FOR UPDATE;
                        """,
                        (ticket_id,),
                    )
                    existing = await cur.fetchone()
                    if not existing:
                        # Distinguish non-existent ticket (404) from unauthorized cross-user/queue access (403)
                        async with system_connection() as sys_conn:
                            async with sys_conn.cursor(row_factory=dict_row) as sys_cur:
                                await sys_cur.execute(
                                    "SELECT id FROM public.tickets WHERE id = %s::uuid;",
                                    (ticket_id,),
                                )
                                if await sys_cur.fetchone():
                                    raise RepositoryPermissionError(
                                        "Access denied: you do not have permission to modify this ticket."
                                    )
                        raise TicketNotFoundError(f"Ticket {ticket_id} does not exist.")

                    clean_updates = {
                        k: _unwrap_value(v) for k, v in updates.items() if v is not None
                    }
                    assert_can_modify_ticket(
                        self.current_user, _normalize_row(existing), clean_updates
                    )

                    if (
                        clean_updates.get("status") == "Resolved"
                        and existing.get("resolved_at") is None
                    ):
                        clean_updates["resolved_at"] = datetime.now(UTC)

                    clean_updates["updated_at"] = datetime.now(UTC)

                    set_fragments: list[str] = []
                    set_params: list[Any] = []
                    for col, val in clean_updates.items():
                        if col == "team_id":
                            set_fragments.append("team_id = %s::uuid")
                        else:
                            set_fragments.append(f"{col} = %s")
                        set_params.append(val)

                    set_params.append(ticket_id)

                    await cur.execute(
                        f"""
                        UPDATE public.tickets
                        SET {", ".join(set_fragments)}
                        WHERE id = %s::uuid
                        RETURNING
                            id, ticket_number, title, description, category,
                            priority, status, requester_id, requester_email,
                            team_id, sla_policy_id, resolution_notes,
                            sla_due_at, resolved_at, created_at, updated_at;
                        """,
                        set_params,
                    )
                    updated = await cur.fetchone()
                    if not updated:
                        raise RepositoryPermissionError(
                            "Row-level security policy rejected ticket update."
                        )

                    new_status = clean_updates.get("status")
                    if new_status and new_status != existing.get("status"):
                        event_type = (
                            "RESOLVED"
                            if new_status == "Resolved"
                            else "TRIAGED"
                            if new_status == "Triaged"
                            else "STATUS_CHANGED"
                        )
                        meta = (
                            {"resolution_notes": clean_updates["resolution_notes"]}
                            if clean_updates.get("resolution_notes")
                            else None
                        )
                        await cur.execute(
                            """
                            INSERT INTO public.ticket_events (
                                ticket_id, actor, event_type,
                                previous_state, new_state, metadata
                            )
                            VALUES (%s::uuid, %s, %s, %s, %s, %s::jsonb);
                            """,
                            (
                                ticket_id,
                                effective_actor,
                                event_type,
                                existing.get("status"),
                                new_status,
                                json.dumps(meta) if meta else None,
                            ),
                        )

                    new_team_id = clean_updates.get("team_id")
                    prev_team_id = (
                        str(existing["team_id"]) if existing.get("team_id") else None
                    )
                    if new_team_id and new_team_id != prev_team_id:
                        await cur.execute(
                            """
                            INSERT INTO public.ticket_events (
                                ticket_id, actor, event_type,
                                previous_state, new_state
                            )
                            VALUES (%s::uuid, %s, 'TEAM_REASSIGNED', %s, %s);
                            """,
                            (
                                ticket_id,
                                effective_actor,
                                prev_team_id,
                                new_team_id,
                            ),
                        )

            return _normalize_row(updated)
        except pg_errors.InsufficientPrivilege as exc:
            raise RepositoryPermissionError(
                "Row-level security policy denied ticket update."
            ) from exc
        except (pg_errors.CheckViolation, pg_errors.ForeignKeyViolation) as exc:
            raise RepositoryValidationError(
                f"Database schema constraint violation: {exc.diag.message_primary}"
            ) from exc

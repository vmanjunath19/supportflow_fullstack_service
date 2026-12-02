import inspect
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status

from app.dependencies import get_authenticated_ticket_repository
from app.repositories.exceptions import (
    RepositoryConflictError,
    RepositoryPermissionError,
    RepositoryValidationError,
    TicketNotFoundError,
)
from app.repositories.postgres import PostgresAuthenticatedTicketRepository
from app.routers.webhooks import get_supabase_admin
from app.schemas.tickets import (
    CreateTicketRequest,
    PaginatedTicketsResponse,
    TicketDetailResponse,
    TicketResponse,
    TicketSlaSummary,
    UpdateTicketRequest,
)
from app.services import resilient_triage

logger = logging.getLogger("supportflow.routers.tickets")

# Mounted in app/main.py under `/api/v1/tickets` and `/api/tickets`
router = APIRouter(tags=["Tickets"])


def _compute_sla_summary(
    sla_due_at: datetime | str | None, status_val: str
) -> TicketSlaSummary:
    if not sla_due_at:
        return TicketSlaSummary(
            sla_due_at=None, is_breached=False, remaining_seconds=None
        )

    due_dt = (
        sla_due_at
        if isinstance(sla_due_at, datetime)
        else datetime.fromisoformat(sla_due_at.replace("Z", "+00:00"))
    )
    if due_dt.tzinfo is None:
        due_dt = due_dt.replace(tzinfo=UTC)

    remaining = int((due_dt - datetime.now(UTC)).total_seconds())
    is_closed = status_val in ("Resolved", "Closed")
    return TicketSlaSummary(
        sla_due_at=due_dt,
        is_breached=(not is_closed and remaining < 0),
        remaining_seconds=remaining,
    )


async def _run_post_creation_automation(ticket: dict) -> None:
    """
    Executes automated classification, team routing, SLA enforcement, and
    Slack/email notifications after authenticated ticket persistence.
    """
    try:
        supabase_admin = get_supabase_admin()

        # Resolve the exported triage entry point from `app.services.resilient_triage`
        triage_fn = (
            getattr(resilient_triage, "execute_resilient_triage", None)
            or getattr(resilient_triage, "run_resilient_triage", None)
            or getattr(resilient_triage, "triage_ticket_with_resilience", None)
            or getattr(resilient_triage, "process_ticket_triage", None)
        )

        if triage_fn is None:
            # Fallback: find the first public async/sync triage function defined in resilient_triage
            for name, fn in inspect.getmembers(resilient_triage, inspect.isfunction):
                if not name.startswith("_") and "triage" in name.lower():
                    triage_fn = fn
                    break

        if triage_fn is None:
            logger.warning(
                "No triage function found in app.services.resilient_triage for ticket_id=%s",
                ticket.get("id"),
            )
            return

        sig = inspect.signature(triage_fn)
        params = list(sig.parameters.keys())
        if len(params) >= 2:
            result = triage_fn(supabase_admin, ticket)
        elif len(params) == 1:
            result = triage_fn(ticket)
        else:
            result = triage_fn()

        if inspect.isawaitable(result):
            await result

        logger.info(
            "Post-creation triage automation completed for ticket_id=%s",
            ticket.get("id"),
        )
    except Exception:
        logger.exception(
            "Post-creation automation failed for ticket_id=%s",
            ticket.get("id"),
        )


@router.get("", response_model=PaginatedTicketsResponse)
async def list_tickets(
    requester_email: str | None = Query(default=None),
    ticket_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    repo: PostgresAuthenticatedTicketRepository = Depends(
        get_authenticated_ticket_repository
    ),
):
    items, total = await repo.list_tickets(
        requester_email=requester_email,
        status=ticket_status,
        limit=limit,
        offset=offset,
    )
    return PaginatedTicketsResponse(
        items=items, total=total, limit=limit, offset=offset
    )


@router.post("", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    payload: CreateTicketRequest,
    background_tasks: BackgroundTasks,
    repo: PostgresAuthenticatedTicketRepository = Depends(
        get_authenticated_ticket_repository
    ),
):
    try:
        created = await repo.create_ticket(
            title=payload.title,
            description=payload.description,
            category=payload.category,
            priority=payload.priority,
            requester_email=str(payload.requester_email),
        )
        background_tasks.add_task(_run_post_creation_automation, created)
        return created
    except RepositoryPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except RepositoryValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except RepositoryConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except Exception as exc:
        logger.exception("Unhandled error in create_ticket")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"{type(exc).__name__}: {exc}",
        ) from exc


@router.get("/{ticket_id}", response_model=TicketDetailResponse)
async def get_ticket_detail(
    ticket_id: str,
    repo: PostgresAuthenticatedTicketRepository = Depends(
        get_authenticated_ticket_repository
    ),
):
    try:
        ticket = await repo.get_ticket_by_id(ticket_id)
    except RepositoryPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc

    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        )

    events = await repo.get_ticket_events(ticket_id)
    sla = _compute_sla_summary(ticket.get("sla_due_at"), ticket.get("status", "New"))
    return TicketDetailResponse(ticket=ticket, sla=sla, audit_events=events)


@router.patch("/{ticket_id}", response_model=TicketResponse)
async def update_ticket(
    ticket_id: str,
    payload: UpdateTicketRequest,
    repo: PostgresAuthenticatedTicketRepository = Depends(
        get_authenticated_ticket_repository
    ),
):
    try:
        return await repo.update_ticket(
            ticket_id,
            updates={
                "status": payload.status,
                "priority": payload.priority,
                "team_id": payload.team_id,
                "resolution_notes": payload.resolution_notes,
            },
            actor=payload.actor,
        )
    except TicketNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except RepositoryPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except RepositoryValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

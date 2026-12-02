from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import (
    get_authenticated_ticket_repository,
    get_user_ticket_repository,
    get_worker_ticket_repository,
)
from app.main import app
from app.repositories import RepositoryValidationError, TicketNotFoundError


class AsyncFakeTicketRepository:
    def __init__(self) -> None:
        self._tickets: dict[str, dict] = {}
        self._events: dict[str, list[dict]] = {}

    async def get_ticket_events(self, ticket_id: str) -> list[dict]:
        return self._events.get(ticket_id, [])

    async def create_ticket(self, **kwargs) -> dict:
        ticket_id = str(uuid4())
        now = datetime.now(timezone.utc)
        ticket = {
            "id": ticket_id,
            "ticket_number": 1000 + len(self._tickets),
            "title": kwargs.get("title"),
            "description": kwargs.get("description"),
            "requester_email": kwargs.get("requester_email"),
            "status": "New",
            "priority": kwargs.get("priority", "Medium"),
            "category": kwargs.get("category", "Other"),
            "assigned_team": kwargs.get("assigned_team", "General Triage Desk"),
            "team_id": None,
            "resolution_notes": None,
            "sla_due_at": (now + timedelta(hours=4)).isoformat(),
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
        }
        self._tickets[ticket_id] = ticket
        self._events[ticket_id] = [
            {
                "id": str(uuid4()),
                "ticket_id": ticket_id,
                "event_type": "ticket_created",
                "action": "created",
                "actor": kwargs.get("requester_email", "system"),
                "details": {"status": "New"},
                "created_at": now.isoformat(),
            }
        ]
        return ticket

    async def update_ticket(
        self,
        ticket_id: str,
        *,
        updates: dict | None = None,
        actor: str | None = None,
        **kwargs,
    ) -> dict:
        ticket = self._tickets.get(ticket_id)
        if not ticket:
            raise TicketNotFoundError("Ticket not found")
        payload = updates or kwargs
        new_status = payload.get("status")
        if new_status is not None:
            new_status_val = new_status.value if hasattr(new_status, "value") else str(new_status)
            if new_status_val == "Resolved" and ticket["status"] == "New":
                raise RepositoryValidationError("Illegal status transition: New -> Resolved")
            ticket["status"] = new_status_val
        if payload.get("resolution_notes") is not None:
            ticket["resolution_notes"] = payload["resolution_notes"]
        now = datetime.now(timezone.utc)
        ticket["updated_at"] = now.isoformat()
        self._events[ticket_id].append(
            {
                "id": str(uuid4()),
                "ticket_id": ticket_id,
                "event_type": "ticket_updated",
                "action": "updated",
                "actor": actor or "agent@supportflow.local",
                "details": {"status": ticket["status"]},
                "created_at": now.isoformat(),
            }
        )
        return ticket

    async def get_ticket(self, ticket_id: str) -> dict | None:
        ticket = self._tickets.get(ticket_id)
        if not ticket:
            return None
        return {
            **ticket,
            "audit_events": self._events.get(ticket_id, []),
            "sla": {"is_breached": False, "due_at": ticket["sla_due_at"]},
        }

    async def get_ticket_by_id(self, ticket_id: str) -> dict | None:
        return await self.get_ticket(ticket_id)

    async def list_audit_events(self, ticket_id: str) -> list[dict]:
        return self._events.get(ticket_id, [])

    async def list_tickets(self, **_kwargs) -> tuple[list[dict], int]:
        items = list(self._tickets.values())
        return items, len(items)


@pytest.fixture
def client() -> TestClient:
    repo = AsyncFakeTicketRepository()
    app.dependency_overrides[get_user_ticket_repository] = lambda: repo
    app.dependency_overrides[get_authenticated_ticket_repository] = lambda: repo
    app.dependency_overrides[get_worker_ticket_repository] = lambda: repo
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_create_transition_and_reject_illegal_update(client: TestClient) -> None:
    create_res = client.post(
        "/api/tickets",
        json={
            "title": "VPN drops every 10 minutes",
            "description": "Disconnects on macOS client after latest OS patch.",
            "requester_email": "dev@example.com",
            "priority": "High",
            "category": "Network",
        },
    )
    assert create_res.status_code == 201
    ticket_id = create_res.json()["id"]

    # Illegal jump: New -> Resolved (must go through In Progress)
    bad_patch = client.patch(
        f"/api/tickets/{ticket_id}",
        json={"status": "Resolved", "resolution_notes": "Restarted gateway"},
    )
    assert bad_patch.status_code in (400, 422)

    # Valid transition: New -> In Progress
    ok_patch = client.patch(
        f"/api/tickets/{ticket_id}",
        json={"status": "In Progress"},
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["status"] == "In Progress"

    # Detail endpoint includes SLA + 2 audit events
    detail = client.get(f"/api/tickets/{ticket_id}").json()
    assert len(detail["audit_events"]) == 2
    assert detail["sla"]["is_breached"] is False
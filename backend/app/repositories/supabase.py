from datetime import UTC, datetime, timedelta
from typing import Any

from supabase import Client

from app.core.supabase_user_client import get_service_role_client

PRIORITY_SLA_HOURS: dict[str, int] = {
    "Urgent": 1,
    "High": 4,
    "Medium": 24,
    "Low": 72,
}


class SupabaseTicketRepository:
    def __init__(self, client: Client | None = None) -> None:
        self.client = client or get_service_role_client()

    def list_tickets(
        self,
        *,
        requester_email: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        query = (
            self.client.table("tickets")
            .select("*", count="exact")
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
        )
        if requester_email:
            query = query.eq("requester_email", requester_email)
        if status:
            query = query.eq("status", status)

        res = query.execute()
        return (res.data or []), (
            res.count if res.count is not None else len(res.data or [])
        )

    def get_ticket_by_id(self, ticket_id: str) -> dict[str, Any] | None:
        res = (
            self.client.table("tickets")
            .select("*")
            .eq("id", ticket_id)
            .maybe_single()
            .execute()
        )
        return res.data if res and res.data else None

    def get_ticket_events(self, ticket_id: str) -> list[dict[str, Any]]:
        res = (
            self.client.table("ticket_events")
            .select("*")
            .eq("ticket_id", ticket_id)
            .order("created_at", desc=False)
            .execute()
        )
        return res.data or []

    def create_ticket(
        self,
        *,
        title: str,
        description: str,
        category: str,
        priority: str,
        requester_id: str,
        requester_email: str,
        actor: str,
    ) -> dict[str, Any]:
        sla_hours = PRIORITY_SLA_HOURS.get(priority, 24)
        sla_due_at = (datetime.now(UTC) + timedelta(hours=sla_hours)).isoformat()

        insert_payload = {
            "title": title,
            "description": description,
            "category": category,
            "priority": priority,
            "status": "New",
            "requester_id": requester_id,
            "requester_email": requester_email,
            "sla_due_at": sla_due_at,
        }

        res = self.client.table("tickets").insert(insert_payload).execute()
        created = res.data[0]

        self.client.table("ticket_events").insert(
            {
                "ticket_id": created["id"],
                "actor": actor,
                "event_type": "CREATED",
                "previous_state": None,
                "new_state": "New",
                "metadata": {"priority": priority, "category": category},
            }
        ).execute()

        return created

    def update_ticket(
        self,
        ticket_id: str,
        *,
        updates: dict[str, Any],
        actor: str,
    ) -> dict[str, Any] | None:
        existing = self.get_ticket_by_id(ticket_id)
        if not existing:
            return None

        clean_updates = {k: v for k, v in updates.items() if v is not None}
        if clean_updates.get("status") == "Resolved" and not existing.get(
            "resolved_at"
        ):
            clean_updates["resolved_at"] = datetime.now(UTC).isoformat()
        clean_updates["updated_at"] = datetime.now(UTC).isoformat()

        res = (
            self.client.table("tickets")
            .update(clean_updates)
            .eq("id", ticket_id)
            .execute()
        )
        if not res.data:
            return None

        updated = res.data[0]

        if "status" in clean_updates and clean_updates["status"] != existing.get(
            "status"
        ):
            event_type = (
                "RESOLVED"
                if clean_updates["status"] == "Resolved"
                else "TRIAGED"
                if clean_updates["status"] == "Triaged"
                else "STATUS_CHANGED"
            )
            self.client.table("ticket_events").insert(
                {
                    "ticket_id": ticket_id,
                    "actor": actor,
                    "event_type": event_type,
                    "previous_state": existing.get("status"),
                    "new_state": clean_updates["status"],
                    "metadata": (
                        {"resolution_notes": clean_updates["resolution_notes"]}
                        if clean_updates.get("resolution_notes")
                        else None
                    ),
                }
            ).execute()

        if "team_id" in clean_updates and clean_updates["team_id"] != existing.get(
            "team_id"
        ):
            self.client.table("ticket_events").insert(
                {
                    "ticket_id": ticket_id,
                    "actor": actor,
                    "event_type": "TEAM_REASSIGNED",
                    "previous_state": existing.get("team_id"),
                    "new_state": clean_updates["team_id"],
                }
            ).execute()

        return updated

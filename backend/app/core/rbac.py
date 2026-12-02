from app.core.auth import AuthenticatedUser
from app.repositories.exceptions import RepositoryPermissionError


def assert_can_view_ticket(user: AuthenticatedUser, ticket: dict) -> None:
    """
    Enforces RBAC & queue isolation:
    - Admins: full visibility.
    - Support Engineers ('agent'): tickets assigned to their `team_ids` queue (or unassigned triage queue).
    - Employees ('customer'): strictly tickets where `requester_id == user.id`.
    Raises RepositoryPermissionError -> HTTP 403 Forbidden otherwise.
    """
    if user.is_admin:
        return

    is_owner = str(ticket.get("requester_id") or "") == user.id
    if is_owner:
        return

    if user.app_role == "agent":
        team_id = ticket.get("team_id")
        if team_id is None or str(team_id) in user.assigned_team_ids:
            return
        raise RepositoryPermissionError(
            "Access denied: ticket is assigned to a support queue outside your team permissions."
        )

    raise RepositoryPermissionError(
        "Access denied: you do not have permission to view another user's ticket."
    )


def assert_can_modify_ticket(
    user: AuthenticatedUser,
    ticket: dict,
    updates: dict,
) -> None:
    """
    Validates both queue/ownership access and field-level RBAC privileges.
    """
    assert_can_view_ticket(user, ticket)

    if user.is_support_staff:
        return

    # Employees ('customer') can only close their own ticket; they cannot triage, resolve, or reassign teams
    forbidden_employee_fields = {"team_id", "priority"} & set(updates.keys())
    if forbidden_employee_fields:
        raise RepositoryPermissionError(
            f"Access denied: employees cannot modify {', '.join(sorted(forbidden_employee_fields))}."
        )

    requested_status = updates.get("status")
    if requested_status is not None and str(requested_status) != "Closed":
        raise RepositoryPermissionError(
            "Access denied: only assigned support engineers can triage or resolve tickets."
        )

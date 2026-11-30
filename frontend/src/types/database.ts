export type TicketStatus =
  | 'New'
  | 'Triaged'
  | 'In Progress'
  | 'Blocked'
  | 'Resolved'
  | 'Closed';

export type TicketPriority = 'Low' | 'Medium' | 'High' | 'Urgent';

export type TicketCategory =
  | 'Hardware'
  | 'Software'
  | 'Network'
  | 'Access & IAM'
  | 'Database & Cloud'
  | 'Other';

export type UserRole = 'End-User' | 'Support Engineer' | 'Admin/Manager';

export interface SupportTeam {
  id: string;
  name: string;
  default_category: TicketCategory | null;
  escalation_email: string;
  is_active: boolean;
  created_at: string;
}

export interface Ticket {
  id: string;
  ticket_number: number;
  title: string;
  description: string;
  category: TicketCategory;
  priority: TicketPriority;
  status: TicketStatus;
  requester_id?: string | null;
  team_id: string | null;
  sla_policy_id: string | null;
  requester_email: string;
  resolution_notes: string | null;
  sla_due_at: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string | null;
  // Joined relation from support_teams
  support_teams?: {
    name: string;
  } | null;
}

export interface TicketEvent {
  id: string;
  ticket_id: string;
  actor: string;
  event_type: string;
  previous_state: string | null;
  new_state: string | null;
  metadata: Record<string, unknown>;
  idempotency_key: string | null;
  created_at: string;
}
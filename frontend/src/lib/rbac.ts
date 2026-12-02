import type { Ticket, TicketStatus, UserRole } from '../types/database';
import type { User } from '@supabase/supabase-js';
import type { AppRole } from '../hooks/useAuthSession';

export function getUserRole(user: User | null | undefined): AppRole {
  const role = user?.app_metadata?.role;
  if (role === 'admin' || role === 'agent') {
    return role;
  }
  return 'customer';
}

export function canAccessAgentWorkspace(role: AppRole): boolean {
  return role === 'agent' || role === 'admin';
}

export function canTriageOrResolveTickets(role: AppRole): boolean {
  return role === 'agent' || role === 'admin';
}

export function canDeleteTickets(role: AppRole): boolean {
  return role === 'admin';
}

export interface RolePermissions {
  role: UserRole;
  description: string;
  canViewAllTickets: boolean;
  canViewSlaGovernance: boolean;
  canCreateTicket: boolean;
  canAssignTeam: boolean;
  canEditResolutionNotes: boolean;
  canTransitionStatus: (currentStatus: TicketStatus, targetStatus: TicketStatus) => boolean;
  canDeleteTicket: boolean;
}

/**
 * Simulated authenticated End-User identity for portal scoping.
 * Matches seeded requester records so switching to End-User displays realistic self-service tickets.
 */
export const SIMULATED_END_USER_EMAIL = 'sarah.jenkins@company.com';

export const ROLE_PERMISSIONS_MATRIX: Record<UserRole, RolePermissions> = {
  'End-User': {
    role: 'End-User',
    description: 'Self-service portal: submit incidents and track personal ticket progress.',
    canViewAllTickets: false,
    canViewSlaGovernance: false,
    canCreateTicket: true,
    canAssignTeam: false,
    canEditResolutionNotes: false,
    canTransitionStatus: () => false,
    canDeleteTicket: false,
  },
  'Support Engineer': {
    role: 'Support Engineer',
    description: 'Operational triage: route tickets, update status workflows, and document resolutions.',
    canViewAllTickets: true,
    canViewSlaGovernance: false,
    canCreateTicket: true,
    canAssignTeam: true,
    canEditResolutionNotes: true,
    canTransitionStatus: (_currentStatus, targetStatus) =>
      ['Triaged', 'In Progress', 'Blocked', 'Resolved', 'Closed'].includes(targetStatus),
    canDeleteTicket: false,
  },
  'Admin/Manager': {
    role: 'Admin/Manager',
    description: 'Full governance: SLA escalation oversight, unrestricted transitions, and ticket deletion.',
    canViewAllTickets: true,
    canViewSlaGovernance: true,
    canCreateTicket: true,
    canAssignTeam: true,
    canEditResolutionNotes: true,
    canTransitionStatus: () => true,
    canDeleteTicket: true,
  },
};

export function getRolePermissions(role: UserRole): RolePermissions {
  return ROLE_PERMISSIONS_MATRIX[role];
}

export function filterTicketsForRole(tickets: Ticket[], role: UserRole): Ticket[] {
  const perms = getRolePermissions(role);
  if (perms.canViewAllTickets) {
    return tickets;
  }
  return tickets.filter(
    (t) => t.requester_email.toLowerCase() === SIMULATED_END_USER_EMAIL.toLowerCase()
  );
}
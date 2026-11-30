import type {
  Ticket,
  TicketCategory,
  TicketEvent,
  TicketPriority,
  TicketStatus,
} from '../types/database';
import type { CreateTicketValidatedData } from './ticketSchema';
import { supabase } from './supabase';

const FRONTEND_TO_BACKEND_CATEGORY: Record<TicketCategory, string> = {
  Software: 'Software & Apps',
  Network: 'Network & VPN',
  Hardware: 'Hardware & Devices',
  'Access & IAM': 'Access & IAM',
  'Database & Cloud': 'Database & Cloud',
  Other: 'Other',
};

const BACKEND_TO_FRONTEND_CATEGORY: Record<string, TicketCategory> = {
  'Software & Apps': 'Software',
  Software: 'Software',
  'Network & VPN': 'Network',
  Network: 'Network',
  'Hardware & Devices': 'Hardware',
  Hardware: 'Hardware',
  'Access & IAM': 'Access & IAM',
  'Database & Cloud': 'Database & Cloud',
  Other: 'Other',
};

function normalizeTicketFromApi(raw: Ticket): Ticket {
  return {
    ...raw,
    category: BACKEND_TO_FRONTEND_CATEGORY[raw.category] ?? raw.category,
  };
}

export class ApiError extends Error {
  readonly status: number;
  readonly details: unknown;

  constructor(message: string, status: number, details?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.details = details;
  }

  get isClientError(): boolean {
    return this.status >= 400 && this.status < 500;
  }
}

export interface PaginatedTicketsResponse {
  items: Ticket[];
  total?: number;
  limit: number;
  offset?: number;
}

export interface TicketDetailResponse {
  ticket: Ticket;
  sla: {
    sla_due_at: string | null;
    is_breached: boolean;
    remaining_seconds: number | null;
  };
  audit_events: TicketEvent[];
}

export interface CreateTicketRequest {
  title: string;
  description: string;
  category: TicketCategory;
  priority: TicketPriority;
  impact?: CreateTicketValidatedData['impact'];
  urgency?: CreateTicketValidatedData['urgency'];
  requester_email: string;
}

export interface UpdateTicketRequest {
  status?: TicketStatus;
  priority?: TicketPriority;
  team_id?: string | null;
  resolution_notes?: string | null;
  actor?: string;
}

export interface TicketListFilters {
  requester_email?: string;
  status?: TicketStatus;
  limit?: number;
  offset?: number;
}

function extractErrorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== 'object') return fallback;
  const record = payload as Record<string, unknown>;

  if (typeof record.detail === 'string') {
    return record.detail;
  }

  // Handle FastAPI / Pydantic 422 validation error arrays
  if (Array.isArray(record.detail) && record.detail.length > 0) {
    const first = record.detail[0] as Record<string, unknown>;
    const loc = Array.isArray(first.loc) ? first.loc.slice(1).join('.') : '';
    const msg = typeof first.msg === 'string' ? first.msg : 'Invalid input';
    return loc ? `${loc}: ${msg}` : msg;
  }

  return fallback;
}

async function getAuthHeader(): Promise<Record<string, string>> {
  try {
    if (!import.meta.env.VITE_SUPABASE_URL || !import.meta.env.VITE_SUPABASE_ANON_KEY) {
      return {};
    }
    const {
      data: { session },
    } = await supabase.auth.getSession();

    return session?.access_token
      ? { Authorization: `Bearer ${session.access_token}` }
      : {};
  } catch {
    return {};
  }
}

async function request<T>(
  url: string,
  init?: RequestInit,
  retryOn401 = true
): Promise<T> {
  let response: Response;
  const authHeader = await getAuthHeader();

  try {
    response = await fetch(url, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...authHeader,
        ...(init?.headers ?? {}),
      },
    });
  } catch (networkErr) {
    throw new ApiError(
      networkErr instanceof Error
        ? `Network error: ${networkErr.message}`
        : 'Unable to reach SupportFlow API. Check your connection.',
      0
    );
  }

  // Refresh an expired Supabase access token once and retry seamlessly
  if (
    response.status === 401 &&
    retryOn401 &&
    import.meta.env.VITE_SUPABASE_URL &&
    import.meta.env.VITE_SUPABASE_ANON_KEY
  ) {
    const { data: refreshed } = await supabase.auth.refreshSession().catch(() => ({
      data: { session: null },
    }));
    if (refreshed.session?.access_token) {
      return request<T>(url, init, false);
    }
  }

  const contentType = response.headers.get('content-type') ?? '';
  const payload = contentType.includes('application/json')
    ? await response.json().catch(() => null)
    : null;

  if (!response.ok) {
    const fallback =
      response.status === 401
        ? 'Authentication required. Please sign in.'
        : response.status === 403
          ? 'Access denied: you do not have permission for this resource.'
          : `Request failed with status ${response.status}`;

    throw new ApiError(
      extractErrorMessage(payload, fallback),
      response.status,
      payload
    );
  }

  return payload as T;
}

export const ticketsApi = {
  async list(filters: TicketListFilters = {}): Promise<PaginatedTicketsResponse> {
    const params = new URLSearchParams();
    params.set('limit', String(filters.limit ?? 50));
    if (filters.offset !== undefined) params.set('offset', String(filters.offset));
    if (filters.requester_email?.trim()) {
      params.set('requester_email', filters.requester_email.trim());
    }
    if (filters.status) {
      params.set('status', filters.status);
    }
    const data = await request<PaginatedTicketsResponse>(
      `/api/tickets?${params.toString()}`
    );
    return {
      ...data,
      items: (data.items ?? []).map(normalizeTicketFromApi),
    };
  },

  async getById(ticketId: string): Promise<TicketDetailResponse> {
    const data = await request<TicketDetailResponse>(
      `/api/tickets/${encodeURIComponent(ticketId)}`
    );
    return {
      ...data,
      ticket: normalizeTicketFromApi(data.ticket),
    };
  },

  async create(body: CreateTicketRequest): Promise<Ticket> {
    const created = await request<Ticket>('/api/tickets', {
      method: 'POST',
      body: JSON.stringify({
        ...body,
        category: FRONTEND_TO_BACKEND_CATEGORY[body.category] ?? body.category,
      }),
    });
    return normalizeTicketFromApi(created);
  },

  async update(ticketId: string, body: UpdateTicketRequest): Promise<Ticket> {
    const updated = await request<Ticket>(
      `/api/tickets/${encodeURIComponent(ticketId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(body),
      }
    );
    return normalizeTicketFromApi(updated);
  },
};
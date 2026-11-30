import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryOptions,
} from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  ticketsApi,
  type CreateTicketRequest,
  type PaginatedTicketsResponse,
  type TicketDetailResponse,
  type TicketListFilters,
  type UpdateTicketRequest,
} from '../lib/apiClient';
import { useAuthSession } from './useAuthSession';
import type { Ticket } from '../types/database';

export const ticketKeys = {
  all: ['tickets'] as const,
  lists: () => [...ticketKeys.all, 'list'] as const,
  list: (filters: TicketListFilters, userId = 'anonymous') =>
    [...ticketKeys.lists(), userId, filters] as const,
  details: () => [...ticketKeys.all, 'detail'] as const,
  detail: (id: string, userId = 'anonymous') =>
    [...ticketKeys.details(), userId, id] as const,
};

export function useTicketsQuery(
  filters: TicketListFilters = {},
  options?: Omit<UseQueryOptions<PaginatedTicketsResponse>, 'queryKey' | 'queryFn'>
) {
  const { user, isLoading: authLoading } = useAuthSession();
  const userId = user?.id ?? 'anonymous';

  return useQuery({
    queryKey: ticketKeys.list(filters, userId),
    queryFn: () => ticketsApi.list(filters),
    enabled: !authLoading && Boolean(user) && (options?.enabled ?? true),
    refetchInterval: 20_000, // Automatic 20s background polling
    ...options,
  });
}

export function useTicketDetailQuery(
  ticketId: string | undefined,
  options?: Omit<UseQueryOptions<TicketDetailResponse>, 'queryKey' | 'queryFn'>
) {
  const { user, isLoading: authLoading } = useAuthSession();
  const userId = user?.id ?? 'anonymous';

  return useQuery({
    queryKey: ticketKeys.detail(ticketId ?? '', userId),
    queryFn: () => ticketsApi.getById(ticketId!),
    enabled: !authLoading && Boolean(user) && Boolean(ticketId) && (options?.enabled ?? true),
    refetchInterval: 20_000,
    ...options,
  });
}

export function useCreateTicketMutation() {
  const queryClient = useQueryClient();
  const { user } = useAuthSession();
  const userId = user?.id ?? 'anonymous';

  return useMutation({
    mutationFn: (payload: CreateTicketRequest) => ticketsApi.create(payload),
    onMutate: async (newTicketInput) => {
      await queryClient.cancelQueries({ queryKey: ticketKeys.lists() });

      const previousLists = queryClient.getQueriesData<PaginatedTicketsResponse>({
        queryKey: ticketKeys.lists(),
      });

      const optimisticTicket: Ticket = {
        id: `temp-${Date.now()}`,
        ticket_number: 0,
        title: newTicketInput.title,
        description: newTicketInput.description,
        category: newTicketInput.category,
        priority: newTicketInput.priority,
        status: 'New',
        requester_id: user?.id ?? null,
        requester_email: newTicketInput.requester_email,
        team_id: null,
        sla_policy_id: null,
        resolution_notes: null,
        sla_due_at: null,
        resolved_at: null,
        created_at: new Date().toISOString(),
        updated_at: null,
      };

      queryClient.setQueriesData<PaginatedTicketsResponse>(
        { queryKey: ticketKeys.lists() },
        (old) => {
          if (!old) return old;
          return {
            ...old,
            items: [optimisticTicket, ...old.items],
          };
        }
      );

      return { previousLists };
    },
    onError: (_err, _newTicket, context) => {
      context?.previousLists.forEach(([queryKey, snapshot]) => {
        queryClient.setQueryData(queryKey, snapshot);
      });
    },
    onSuccess: (created) => {
      const formattedId = `INC-${String(created.ticket_number).padStart(4, '0')}`;
      toast.success(`Ticket ${formattedId} created successfully`);
      queryClient.setQueryData<TicketDetailResponse>(
        ticketKeys.detail(created.id, userId),
        {
          ticket: created,
          sla: {
            sla_due_at: created.sla_due_at,
            is_breached: false,
            remaining_seconds: null,
          },
          audit_events: [],
        }
      );
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ticketKeys.lists() });
    },
  });
}

export function useUpdateTicketMutation(ticketId: string) {
  const queryClient = useQueryClient();
  const { user } = useAuthSession();
  const userId = user?.id ?? 'anonymous';

  return useMutation({
    mutationFn: (updates: UpdateTicketRequest) => ticketsApi.update(ticketId, updates),
    onMutate: async (updates) => {
      await queryClient.cancelQueries({ queryKey: ticketKeys.detail(ticketId, userId) });
      await queryClient.cancelQueries({ queryKey: ticketKeys.lists() });

      const previousDetail = queryClient.getQueryData<TicketDetailResponse>(
        ticketKeys.detail(ticketId, userId)
      );
      const previousLists = queryClient.getQueriesData<PaginatedTicketsResponse>({
        queryKey: ticketKeys.lists(),
      });

      const nowIso = new Date().toISOString();

      queryClient.setQueryData<TicketDetailResponse>(
        ticketKeys.detail(ticketId, userId),
        (old) => {
          if (!old) return old;
          return {
            ...old,
            ticket: {
              ...old.ticket,
              ...updates,
              updated_at: nowIso,
            },
          };
        }
      );

      queryClient.setQueriesData<PaginatedTicketsResponse>(
        { queryKey: ticketKeys.lists() },
        (old) => {
          if (!old) return old;
          return {
            ...old,
            items: old.items.map((item) =>
              item.id === ticketId ? { ...item, ...updates, updated_at: nowIso } : item
            ),
          };
        }
      );

      return { previousDetail, previousLists };
    },
    onError: (_err, _updates, context) => {
      if (context?.previousDetail) {
        queryClient.setQueryData(
          ticketKeys.detail(ticketId, userId),
          context.previousDetail
        );
      }
      context?.previousLists.forEach(([queryKey, snapshot]) => {
        queryClient.setQueryData(queryKey, snapshot);
      });
    },
    onSuccess: (updatedTicket) => {
      toast.success(
        `INC-${String(updatedTicket.ticket_number).padStart(4, '0')} updated`
      );
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ticketKeys.detail(ticketId, userId) });
      void queryClient.invalidateQueries({ queryKey: ticketKeys.lists() });
    },
  });
}
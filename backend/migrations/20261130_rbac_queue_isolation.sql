-- =============================================================================
-- SupportFlow RBAC & Queue-Level Tenant Isolation RLS Policies
-- =============================================================================

-- 1. Helper functions reading verified Supabase JWT app_metadata claims
CREATE OR REPLACE FUNCTION public.is_admin()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT COALESCE((auth.jwt() -> 'app_metadata' ->> 'role') = 'admin', FALSE);
$$;

CREATE OR REPLACE FUNCTION public.is_support_engineer()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT COALESCE((auth.jwt() -> 'app_metadata' ->> 'role') = 'agent', FALSE);
$$;

-- Checks whether an agent belongs to the ticket's assigned team_id
-- (`app_metadata.team_ids` is a JSON array of UUID strings, e.g. ["uuid-1", "uuid-2"])
CREATE OR REPLACE FUNCTION public.can_access_assigned_queue(p_team_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT
    public.is_admin()
    OR (
      public.is_support_engineer()
      AND (
        -- Unassigned queue awaiting triage OR assigned to one of the engineer's teams
        p_team_id IS NULL
        OR EXISTS (
          SELECT 1
          FROM jsonb_array_elements_text(
            COALESCE(auth.jwt() -> 'app_metadata' -> 'team_ids', '[]'::jsonb)
          ) AS assigned_team(id)
          WHERE assigned_team.id = p_team_id::text
        )
      )
    );
$$;

-- =============================================================================
-- 2. Replace `public.tickets` RLS Policies with Strict Role & Queue Isolation
-- =============================================================================
ALTER TABLE public.tickets ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "tickets_select_own_or_staff" ON public.tickets;
DROP POLICY IF EXISTS "tickets_insert_authenticated_own" ON public.tickets;
DROP POLICY IF EXISTS "tickets_update_own_or_staff" ON public.tickets;
DROP POLICY IF EXISTS "tickets_delete_admin_only" ON public.tickets;

CREATE POLICY "tickets_rbac_select"
  ON public.tickets
  FOR SELECT
  TO authenticated
  USING (
    requester_id = auth.uid()
    OR public.can_access_assigned_queue(team_id)
  );

CREATE POLICY "tickets_rbac_insert"
  ON public.tickets
  FOR INSERT
  TO authenticated
  WITH CHECK (
    requester_id = auth.uid()
    OR public.is_admin()
  );

CREATE POLICY "tickets_rbac_update"
  ON public.tickets
  FOR UPDATE
  TO authenticated
  USING (
    requester_id = auth.uid()
    OR public.can_access_assigned_queue(team_id)
  )
  WITH CHECK (
    requester_id = auth.uid()
    OR public.can_access_assigned_queue(team_id)
  );

CREATE POLICY "tickets_rbac_delete"
  ON public.tickets
  FOR DELETE
  TO authenticated
  USING (public.is_admin());

-- =============================================================================
-- 3. Replace `public.ticket_events` RLS Policies to Match Parent Ticket RBAC
-- =============================================================================
ALTER TABLE public.ticket_events ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "ticket_events_select_parent_owner_or_staff" ON public.ticket_events;
DROP POLICY IF EXISTS "ticket_events_insert_parent_owner_or_staff" ON public.ticket_events;

CREATE POLICY "ticket_events_rbac_select"
  ON public.ticket_events
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.tickets AS t
      WHERE t.id = ticket_events.ticket_id
        AND (
          t.requester_id = auth.uid()
          OR public.can_access_assigned_queue(t.team_id)
        )
    )
  );

CREATE POLICY "ticket_events_rbac_insert"
  ON public.ticket_events
  FOR INSERT
  TO authenticated
  WITH CHECK (
    EXISTS (
      SELECT 1
      FROM public.tickets AS t
      WHERE t.id = ticket_events.ticket_id
        AND (
          t.requester_id = auth.uid()
          OR public.can_access_assigned_queue(t.team_id)
        )
    )
  );
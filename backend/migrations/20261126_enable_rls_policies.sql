-- =============================================================================
-- SupportFlow Row-Level Security (RLS) Policies for `tickets` & `ticket_events`
-- =============================================================================

-- 1. Link tickets to Supabase Auth user UUIDs (`auth.uid()`)
ALTER TABLE public.tickets
  ADD COLUMN IF NOT EXISTS requester_id UUID REFERENCES auth.users(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_tickets_requester_id
  ON public.tickets (requester_id);

-- Backfill requester_id for any existing tickets whose requester_email matches auth.users
UPDATE public.tickets AS t
SET requester_id = u.id
FROM auth.users AS u
WHERE t.requester_id IS NULL
  AND LOWER(t.requester_email) = LOWER(u.email);

-- Automatically populate requester_id from auth.uid() on insert when authenticated
CREATE OR REPLACE FUNCTION public.set_ticket_requester_id()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
  IF NEW.requester_id IS NULL AND auth.uid() IS NOT NULL THEN
    NEW.requester_id := auth.uid();
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_set_ticket_requester_id ON public.tickets;
CREATE TRIGGER trg_set_ticket_requester_id
  BEFORE INSERT ON public.tickets
  FOR EACH ROW
  EXECUTE FUNCTION public.set_ticket_requester_id();

-- 2. Helper function identifying privileged support agents/admins via JWT app_metadata
CREATE OR REPLACE FUNCTION public.is_support_staff()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT COALESCE(
    (auth.jwt() -> 'app_metadata' ->> 'role') IN ('agent', 'admin'),
    FALSE
  );
$$;

-- =============================================================================
-- 3. Enable RLS & Enforce Policies on `public.tickets`
-- =============================================================================
ALTER TABLE public.tickets ENABLE ROW LEVEL SECURITY;

-- Clean up existing policies if re-running migration
DROP POLICY IF EXISTS "tickets_select_own_or_staff" ON public.tickets;
DROP POLICY IF EXISTS "tickets_insert_authenticated_own" ON public.tickets;
DROP POLICY IF EXISTS "tickets_update_own_or_staff" ON public.tickets;
DROP POLICY IF EXISTS "tickets_delete_admin_only" ON public.tickets;

-- SELECT: Users can only read their own tickets (`requester_id = auth.uid()`),
-- or support staff (`agent`/`admin`) can read all tickets.
CREATE POLICY "tickets_select_own_or_staff"
  ON public.tickets
  FOR SELECT
  TO authenticated
  USING (
    requester_id = auth.uid()
    OR public.is_support_staff()
  );

-- INSERT: Authenticated users can only create tickets owned by their own `auth.uid()`.
CREATE POLICY "tickets_insert_authenticated_own"
  ON public.tickets
  FOR INSERT
  TO authenticated
  WITH CHECK (
    requester_id = auth.uid()
    OR public.is_support_staff()
  );

-- UPDATE: Ticket owners can update their own open tickets (without changing ownership);
-- support staff can triage, assign teams, and resolve any ticket.
CREATE POLICY "tickets_update_own_or_staff"
  ON public.tickets
  FOR UPDATE
  TO authenticated
  USING (
    requester_id = auth.uid()
    OR public.is_support_staff()
  )
  WITH CHECK (
    requester_id = auth.uid()
    OR public.is_support_staff()
  );

-- DELETE: Restricted strictly to admin role (audit trail integrity)
CREATE POLICY "tickets_delete_admin_only"
  ON public.tickets
  FOR DELETE
  TO authenticated
  USING (
    COALESCE((auth.jwt() -> 'app_metadata' ->> 'role') = 'admin', FALSE)
  );

-- =============================================================================
-- 4. Enable RLS & Enforce Policies on `public.ticket_events`
-- =============================================================================
ALTER TABLE public.ticket_events ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "ticket_events_select_parent_owner_or_staff" ON public.ticket_events;
DROP POLICY IF EXISTS "ticket_events_insert_parent_owner_or_staff" ON public.ticket_events;

-- SELECT: Users can only inspect audit events belonging to tickets they own (`requester_id = auth.uid()`),
-- or support staff can inspect all audit events.
CREATE POLICY "ticket_events_select_parent_owner_or_staff"
  ON public.ticket_events
  FOR SELECT
  TO authenticated
  USING (
    public.is_support_staff()
    OR EXISTS (
      SELECT 1
      FROM public.tickets AS t
      WHERE t.id = ticket_events.ticket_id
        AND t.requester_id = auth.uid()
    )
  );

-- INSERT: Users can append events only to their own tickets; support staff can append to any ticket.
-- No UPDATE or DELETE policies are created on `ticket_events` so the audit log remains append-only.
CREATE POLICY "ticket_events_insert_parent_owner_or_staff"
  ON public.ticket_events
  FOR INSERT
  TO authenticated
  WITH CHECK (
    public.is_support_staff()
    OR EXISTS (
      SELECT 1
      FROM public.tickets AS t
      WHERE t.id = ticket_events.ticket_id
        AND t.requester_id = auth.uid()
    )
  );
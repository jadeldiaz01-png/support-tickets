\set ON_ERROR_STOP on
-- Run after the exact checkout's Alembic upgrade, as its migration owner.
-- Audit of API reads and writes at 95ed55ef28dba94a2e95c33b59131f95df84da3c.
BEGIN;
DO $guard$
BEGIN
  IF current_database() <> 'support_stage' OR current_user <> 'support_stage_migrator' THEN
    RAISE EXCEPTION 'Dedicated Support staging database and owner only';
  END IF;
  IF (SELECT count(*) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='public' AND c.relname IN
      ('tenants','users','customers','tickets','ticket_assignments','ticket_messages','ticket_events','outbox_events','audit_events')
      AND c.relrowsecurity AND c.relforcerowsecurity) <> 9 THEN
    RAISE EXCEPTION 'Expected staging tables with FORCE ROW LEVEL SECURITY are missing';
  END IF;
END
$guard$;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM support_stage_runtime;
GRANT SELECT ON public.users, public.customers, public.tickets, public.ticket_assignments TO support_stage_runtime;
GRANT INSERT ON public.tickets, public.ticket_assignments, public.ticket_messages,
   public.ticket_events, public.outbox_events, public.audit_events TO support_stage_runtime;
GRANT UPDATE ON public.tickets, public.ticket_assignments TO support_stage_runtime;
COMMIT;

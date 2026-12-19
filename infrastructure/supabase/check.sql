-- Run in the Supabase SQL editor after the migrations (docs/hosting.md, step 4).
-- Each query must return no rows.

-- 1. Tables that the Data API roles can still use.
SELECT table_name, grantee, privilege_type
FROM information_schema.role_table_grants
WHERE table_schema = 'public' AND grantee IN ('anon', 'authenticated');

-- 2. Tables without Row Level Security switched on and forced. Three need none, by design:
--    alembic_version; tools, the shared catalog (agent_app may only read it); schedule_due, ids
--    and times only (see migration 0017).
SELECT relname
FROM pg_class
WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'
  AND relname NOT IN ('alembic_version', 'tools', 'schedule_due')
  AND NOT (relrowsecurity AND relforcerowsecurity);

-- 3. The runtime role must not be able to get round Row Level Security.
SELECT rolname FROM pg_roles
WHERE rolname = 'agent_app' AND (rolsuper OR rolbypassrls);

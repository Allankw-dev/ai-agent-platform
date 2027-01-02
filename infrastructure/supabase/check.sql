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

-- 4. Deleting an account also deletes its sign-in account (migration 0025, docs/auth.md). The
--    function that does it runs as its owner, who must be allowed to.
SELECT pg_get_userbyid(p.proowner) AS owner_cannot_delete_sign_in_accounts
FROM pg_proc p
WHERE p.proname = 'app_delete_current_user'
  AND NOT has_table_privilege(p.proowner, 'auth.users', 'DELETE');

-- 5. The server may add to the audit log but never change or remove an entry.
SELECT 'audit_logs' AS agent_app_can_change, privilege
FROM unnest(ARRAY['UPDATE', 'DELETE', 'TRUNCATE']) AS privilege
WHERE has_table_privilege('agent_app', 'public.audit_logs', privilege);

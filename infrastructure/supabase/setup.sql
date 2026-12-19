-- Run once in the Supabase SQL editor, BEFORE the first migration (docs/hosting.md, step 2).
-- It mirrors infrastructure/docker/postgres-init.sql for a Supabase project, where the owner
-- role that runs migrations is "postgres".
--
-- Replace CHOOSE-A-LONG-PASSWORD with a new password of your own (letters and digits, 32 or
-- more). Do not save the edited file: the password goes only into DATABASE_URL on the server.

-- The runtime role: not a superuser, cannot bypass Row Level Security.
CREATE ROLE agent_app LOGIN PASSWORD 'CHOOSE-A-LONG-PASSWORD'
    NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;

GRANT CONNECT ON DATABASE postgres TO agent_app;
GRANT USAGE ON SCHEMA public TO agent_app;

-- Tables and sequences the migrations create are usable by agent_app (the migrations then
-- narrow this table by table, as in development).
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO agent_app;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO agent_app;

-- Supabase lets its Data API roles use every new table in "public" by default. Ackgate does not
-- use the Data API (turn it off as well): nobody but the server should reach these tables.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE ALL ON TABLES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE ALL ON SEQUENCES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE ALL ON FUNCTIONS FROM anon, authenticated;

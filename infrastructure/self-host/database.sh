#!/usr/bin/env bash
# Runs once, when the database is first made: gives it what a new Supabase project has, so that the
# migrations, check.sql and the backup scripts are the same everywhere.
set -euo pipefail

sql() { psql --no-psqlrc --quiet --set ON_ERROR_STOP=1 --username postgres --dbname postgres; }

sql <<SQL
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN;
CREATE ROLE dashboard_user NOLOGIN;
CREATE ROLE supabase_auth_admin LOGIN PASSWORD '$AUTH_DB_PASSWORD'
    NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
ALTER ROLE supabase_auth_admin SET search_path = auth;
CREATE SCHEMA auth AUTHORIZATION supabase_auth_admin;
GRANT CREATE ON DATABASE postgres TO supabase_auth_admin;
SQL

sed "s/CHOOSE-A-LONG-PASSWORD/$APP_DB_PASSWORD/" /setup.sql | sql

#!/usr/bin/env bash
# Proves that a backup can be restored: starts a database server inside this container, restores
# the file with restore.sh, checks the result and throws it all away. It reaches no other
# database and needs no network. See docs/backups.md.
# Usage: drill.sh /backups/<file>, with BACKUP_PASSPHRASE.
source "$(dirname "$0")/common.sh"

[ $# -eq 1 ] || fail "Say which backup file to test."
here="$(cd "$(dirname "$0")" && pwd)"
open_backup "$1"

data="$(gosu postgres mktemp -d)"
gosu postgres initdb -D "$data" --auth=trust --encoding=UTF8 >/dev/null
SERVER="$data"
gosu postgres pg_ctl -D "$data" -w -o "-c listen_addresses='' -c fsync=off" -l "$data/server.log" \
    start >/dev/null || fail "The test server did not start."
export DATABASE_URL="postgresql:///postgres?host=/var/run/postgresql&user=postgres"
export PGSSLMODE=disable
use_database

# What a new Supabase project has before the restore: its roles and the sign-in tables.
query --command "CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role;
    CREATE ROLE supabase_auth_admin; CREATE ROLE dashboard_user; CREATE SCHEMA auth;"
if grep -qE ' TABLE auth users ' "$WORK/contents"; then
    grep -E '^[0-9]+; [0-9]+ [0-9]+ TABLE auth (users|identities) ' "$WORK/contents" >"$WORK/auth"
    pg_restore --dbname "$DATABASE_URL" --no-owner --no-acl --exit-on-error \
        --use-list "$WORK/auth" "$WORK/archive"
else
    query --command "CREATE TABLE auth.users (id uuid PRIMARY KEY)"
fi
query --file "$here/../supabase/setup.sql"

started=$(date +%s)
bash "$here/restore.sh" "$1"

problems=$(query --file "$here/../supabase/check.sql")
[ -z "$problems" ] || fail "The restored database fails infrastructure/supabase/check.sql: $problems"
seen=$(query --command "SET ROLE agent_app" --command "SELECT count(*) FROM organizations")
[ "$seen" = 0 ] || fail "The server's role can see $seen organizations without saying which."

echo "What came back, in rows:"
query --output "$WORK/count.sql" --command "SELECT string_agg(
        format('SELECT %L AS table, count(*) AS rows FROM %s', oid::regclass, oid::regclass),
        ' UNION ALL ' ORDER BY oid::regclass::text)
    FROM pg_class WHERE relkind = 'r'
      AND (relnamespace = 'public'::regnamespace OR oid = 'auth.users'::regclass)"
psql --no-psqlrc --quiet --dbname "$DATABASE_URL" --pset footer=off --file "$WORK/count.sql"
echo "Migration: $(query --command "SELECT version_num FROM alembic_version")"
echo "PASSED in $(($(date +%s) - started)) seconds: $(basename "$1") can be restored."

#!/usr/bin/env bash
# Backs up a real (migrated, filled) database, restores it into an empty one and compares every row.
# Needs Docker only. CI runs it; on a computer: bash infrastructure/backup/test.sh <server image>
# The image is backend/Dockerfile.prod, built as ackgate-api (it holds the migrations).
set -euo pipefail

API_IMAGE="${1:-ackgate-api}"
PG_IMAGE="${PG_IMAGE:-postgres:17}"
ID="ackgate-backup-test-$$"
export MSYS_NO_PATHCONV=1 # Git Bash on Windows: leave container paths alone
cd "$(dirname "$0")/../.."
REPO="$(pwd -W 2>/dev/null || pwd)"
export BACKUP_PASSPHRASE="test-passphrase-only-for-this-run"

cleanup() {
    docker rm -f "$ID-db" >/dev/null 2>&1 || true
    docker volume rm "$ID-files" >/dev/null 2>&1 || true
    docker network rm "$ID" >/dev/null 2>&1 || true
    rm -f "$results" "$results.drill"
}
trap cleanup EXIT

results="$(mktemp)"
check() { # name, expected, actual
    if [ "$2" = "$3" ]; then echo "ok    $1" | tee -a "$results"; else
        echo "FAIL  $1" | tee -a "$results"
        diff <(echo "$2") <(echo "$3") | head -20 || true
    fi
}
sql() { docker exec -i "$ID-db" psql -X -q -v ON_ERROR_STOP=1 -U postgres -d "$1" -At; }
tool() { # extra docker options..., then -- and the script with its arguments
    local options=()
    while [ "$1" != "--" ]; do options+=("$1"); shift; done
    local script="$2"
    shift 2
    docker run --rm --network "${NETWORK:-$ID}" -v "$ID-files:/backups" \
        -v "$REPO/infrastructure:/infrastructure:ro" -e BACKUP_PASSPHRASE -e PGSSLMODE=disable \
        ${options[@]+"${options[@]}"} "$PG_IMAGE" bash "/infrastructure/backup/$script" "$@"
}
files() { docker run --rm -v "$ID-files:/backups" "$PG_IMAGE" bash -c "$1"; }
address() { echo "postgresql://postgres:test@$ID-db:5432/$1"; }
refused() { # name, the words the message must contain, then the command
    local name="$1" words="$2" output
    shift 2
    if output=$("$@" 2>&1); then check "$name" "refused" "went ahead"; return; fi
    case "$output" in *"$words"*) check "$name" yes yes ;; *) check "$name" "$words" "$output" ;; esac
}
# One line per table: its name, its number of rows and a checksum of everything in them.
fingerprint() {
    sql "$1" <<'SQL'
SELECT format('SELECT %L, count(*), md5(coalesce(string_agg(t::text, chr(10) ORDER BY t::text), '''')) FROM %s t;',
              c.oid::regclass, c.oid::regclass)
FROM pg_class c
WHERE c.relkind = 'r' AND (c.relnamespace = 'public'::regnamespace
      OR c.oid IN ('auth.users'::regclass, 'auth.identities'::regclass))
ORDER BY c.oid::regclass::text \gexec
SQL
}
# What protects the rows: policies, forced RLS, permissions and functions. Postgres words a check
# like "status IN (...)" differently once it has been dumped, so casts and brackets are left out.
protection() {
    sql "$1" <<'SQL'
SELECT 'policy', polrelid::regclass, polname, polcmd, pg_get_expr(polqual, polrelid), pg_get_expr(polwithcheck, polrelid) FROM pg_policy ORDER BY polrelid::regclass::text, polname;
SELECT 'table', oid::regclass, relrowsecurity, relforcerowsecurity,
       (SELECT string_agg(a::text, ',' ORDER BY a::text) FROM unnest(coalesce(relacl, acldefault('r', relowner))) a)
FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'S') ORDER BY relname;
SELECT 'function', oid::regprocedure, prosecdef, md5(prosrc),
       (SELECT string_agg(a::text, ',' ORDER BY a::text) FROM unnest(proacl) a)
FROM pg_proc WHERE pronamespace = 'public'::regnamespace ORDER BY oid::regprocedure::text;
SELECT 'constraint', conrelid::regclass, conname, convalidated,
       regexp_replace(pg_get_constraintdef(oid), '::character varying|::text|\[\]|[() ]', '', 'g') FROM pg_constraint WHERE connamespace = 'public'::regnamespace ORDER BY conrelid::regclass::text, conname;
SELECT 'index', indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 2;
SQL
}
defaults() {
    sql "$1" <<<"SELECT defaclrole::regrole, defaclobjtype, a::text
        FROM pg_default_acl, unnest(defaclacl) a ORDER BY 1, 2, 3"
}
# A database as Supabase gives it: the Data API roles, sign-in tables, then our setup.sql.
new_database() {
    echo "CREATE DATABASE $1" | sql postgres
    sql "$1" <<'SQL'
CREATE SCHEMA auth;
CREATE TABLE auth.users (id uuid PRIMARY KEY, email text, encrypted_password text,
    confirmed_at timestamptz GENERATED ALWAYS AS ('2026-01-01 00:00:00+00'::timestamptz) STORED);
CREATE TABLE auth.identities (id uuid PRIMARY KEY, email text,
    user_id uuid NOT NULL REFERENCES auth.users ON DELETE CASCADE);
CREATE TABLE auth.sessions (id uuid PRIMARY KEY, user_id uuid REFERENCES auth.users, secret text);
SQL
    sed 's/^GRANT CONNECT ON DATABASE postgres/GRANT CONNECT ON DATABASE '"$1"'/; /^CREATE ROLE agent_app/,/;$/d' \
        infrastructure/supabase/setup.sql | sql "$1"
}

docker network create "$ID" >/dev/null
docker volume create "$ID-files" >/dev/null
docker run -d --name "$ID-db" --network "$ID" -e POSTGRES_PASSWORD=test "$PG_IMAGE" >/dev/null
for _ in $(seq 1 60); do
    docker exec "$ID-db" pg_isready -q -h 127.0.0.1 -U postgres && break
    sleep 0.5
done
sql postgres <<'SQL'
CREATE ROLE anon; CREATE ROLE authenticated;
CREATE ROLE agent_app LOGIN PASSWORD 'test' NOSUPERUSER NOBYPASSRLS;
SQL
new_database live
new_database empty
docker run --rm --network "$ID" -e MIGRATION_DATABASE_URL="postgresql+psycopg://postgres:test@$ID-db:5432/live" \
    "$API_IMAGE" alembic upgrade head 2>/dev/null
sql live <<'SQL'
INSERT INTO users (id, email, full_name)
SELECT gen_random_uuid(), 'person' || n || '@example.com', 'Zoë "quoted", tab' || chr(9) || n FROM generate_series(1, 200) n;
INSERT INTO auth.users (id, email, encrypted_password) SELECT id, email, 'hash-of-' || email FROM users;
INSERT INTO auth.identities SELECT gen_random_uuid(), email, id FROM auth.users;
INSERT INTO auth.sessions SELECT gen_random_uuid(), id, 'LIVE-SESSION-SECRET' FROM auth.users;
INSERT INTO organizations (name, slug, created_by_id) SELECT 'Org ' || email, 'org-' || id, id FROM users LIMIT 50;
INSERT INTO organization_members (org_id, user_id, role) SELECT id, created_by_id, 'owner' FROM organizations;
INSERT INTO audit_logs (org_id, action, resource_type, details)
SELECT o.id, 'organization.created', 'organization', jsonb_build_object('n', n, 'text', E'line\nline \\ 日本')
FROM organizations o, generate_series(1, 20) n;
-- One organization with a finished run, one being carried out and one waiting for a person.
CREATE TEMPORARY TABLE it AS SELECT id AS org_id, gen_random_uuid() AS agent, gen_random_uuid() AS version
FROM organizations LIMIT 1;
INSERT INTO agents (id, org_id, name) SELECT agent, org_id, 'Helper' FROM it;
INSERT INTO agent_versions (id, org_id, agent_id, version, system_instructions, model)
SELECT version, org_id, agent, 1, 'Help.', 'a-model' FROM it;
INSERT INTO agent_runs (org_id, agent_id, agent_version_id, trigger, status, event_seq)
SELECT org_id, agent, version, 'manual', status, 3
FROM it, unnest(ARRAY['succeeded', 'running', 'awaiting_approval']) status;
INSERT INTO run_steps (org_id, run_id, sequence, step_type, status)
SELECT org_id, id, 1, 'tool_call', 'awaiting_approval' FROM agent_runs WHERE status = 'awaiting_approval';
INSERT INTO approvals (org_id, run_id, run_step_id, tool_key, proposed_input)
SELECT org_id, run_id, id, 'http_request', '{}' FROM run_steps;
SQL

echo "== A backup"
tool -e DATABASE_URL="$(address live)" -- backup.sh >/dev/null
name=$(files 'ls /backups')
check "makes one file, named by its time" 1 "$(grep -cE '^ackgate-[0-9]{8}T[0-9]{6}Z\.dump\.gpg$' <<<"$name")"
check "only its owner can read the file" 600 "$(files 'stat -c %a /backups/*')"
check "nothing in it can be read without the passphrase" 0 \
    "$(files 'grep -acE "PGDMP|example.com|hash-of" /backups/*' || true)"

# The drill has its own server and no network, so it can run while the restore is tested.
NETWORK=none tool -- drill.sh "/backups/$name" >"$results.drill" 2>&1 &

echo "== A restore"
tool -e DATABASE_URL="$(address empty)" -- restore.sh "/backups/$name" >/dev/null
check "every row is the same" "$(fingerprint live)" "$(fingerprint empty)"
check "rows were there to compare" 1000 "$(echo 'SELECT count(*) FROM audit_logs' | sql empty)"
check "policies, permissions, functions, constraints and indexes are the same" \
    "$(protection live)" "$(protection empty)"
check "the default permissions for later migrations are the same" "$(defaults live)" "$(defaults empty)"
check "the server cannot rewrite the audit log" "f f" "$(sql empty <<<"SELECT
    has_table_privilege('agent_app', 'audit_logs', 'UPDATE') || ' ' ||
    has_table_privilege('agent_app', 'audit_logs', 'DELETE')" | sed 's/false/f/g')"
check "live sessions are not carried over" 0 "$(echo 'SELECT count(*) FROM auth.sessions' | sql empty)"
check "the database check passes" "" "$(sql empty <infrastructure/supabase/check.sql)"
refused "a database that is in use is left alone" "already has tables" \
    tool -e DATABASE_URL="$(address empty)" -- restore.sh "/backups/$name"

echo "== Runs that were open when the backup was made"
sql empty <infrastructure/backup/after-restore.sql
sql empty <infrastructure/backup/after-restore.sql # twice is harmless
check "are cancelled, and finished ones are not touched" "cancelled 4|cancelled 5|succeeded 3" \
    "$(sql empty <<<"SELECT string_agg(status || ' ' || event_seq, '|' ORDER BY status, event_seq) FROM agent_runs")"
check "their approval and its step are settled" "cancelled skipped" \
    "$(sql empty <<<"SELECT a.status || ' ' || s.status FROM approvals a JOIN run_steps s ON s.id = a.run_step_id")"
check "run.cancelled is the last event of each" "4 approval.decided|4 run.cancelled|5 run.cancelled" \
    "$(sql empty <<<"SELECT string_agg(seq || ' ' || type, '|' ORDER BY seq, type) FROM run_events")"
check "the activity record says so" 3 \
    "$(sql empty <<<"SELECT count(*) FROM audit_logs WHERE details->>'reason' = 'restored_from_backup'")"

echo "== A drill"
wait || true
drill=$(cat "$results.drill")
check "counts what came back" 1 "$(grep -cE '^ *audit_logs +\| +1000$' <<<"$drill")"
check "says it passed" 1 "$(grep -c '^PASSED' <<<"$drill" || echo "$drill")"

echo "== What must be refused"
files "head -c \$((\$(stat -c %s /backups/$name) / 2)) /backups/$name >/backups/cut.gpg"
# None of these changes anything, so they run side by side.
refused "a wrong passphrase, on restore" "passphrase" \
    tool -e BACKUP_PASSPHRASE=some-other-long-passphrase -- drill.sh "/backups/$name" &
refused "a new passphrase in a folder with older backups" "different passphrase" \
    tool -e DATABASE_URL="$(address live)" -e BACKUP_PASSPHRASE=some-other-long-passphrase -- backup.sh &
refused "a short passphrase" "at least 20" \
    tool -e DATABASE_URL="$(address live)" -e BACKUP_PASSPHRASE=short -- backup.sh &
refused "a role that cannot see every row" "row-level security" \
    tool -e DATABASE_URL="postgresql://agent_app:test@$ID-db:5432/live" -- backup.sh &
refused "a file that was cut short" "damaged" tool -- drill.sh /backups/cut.gpg &
wait
check "failed backups leave no file behind" "$name" "$(files 'rm /backups/cut.gpg; ls -A /backups')"

echo "== Old backups"
files "cd /backups; for days in 27 29 400; do
    cp $name \"ackgate-\$(date -u -d \"\$days days ago\" +%Y%m%dT%H%M%SZ).dump.gpg\"; done
    touch -d '2 years ago' holiday.gpg"
tool -e DATABASE_URL="$(address live)" -- backup.sh >/dev/null
check "go after 28 days, and only once a new one is safe" 3 "$(files 'ls /backups/ackgate-* | wc -l')"
check "other files in the folder are left alone" 1 "$(files 'ls /backups/holiday.gpg | wc -l')"

if grep -q '^FAIL' "$results"; then
    echo "$(grep -c '^FAIL' "$results") failed"
    exit 1
fi
echo "All $(wc -l <"$results") checks passed."

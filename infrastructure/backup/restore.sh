#!/usr/bin/env bash
# Puts a backup into an EMPTY database on which infrastructure/supabase/setup.sql has been run.
# All or nothing: if any part fails, the database is left as it was. See docs/backups.md.
# Usage: restore.sh /backups/<file>, with DATABASE_URL (the owner) and BACKUP_PASSPHRASE.
source "$(dirname "$0")/common.sh"

[ $# -eq 1 ] || fail "Say which backup file to restore."
use_database
open_backup "$1"

tables=$(query --command "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'") ||
    fail "Cannot reach the database."
[ "$tables" = 0 ] || fail "This database already has tables. Restore into a new, empty one."
[ "$(query --command "SELECT count(*) FROM pg_roles WHERE rolname = 'agent_app'")" = 1 ] ||
    fail "The role agent_app is missing. Run infrastructure/supabase/setup.sql first."

# Everything in "public" except default permissions (setup.sql sets ours; Supabase's belong to a
# role we cannot act as), and the rows of the sign-in accounts: Supabase makes those tables itself.
# They already have their foreign key, so the accounts go in before the identities that need them.
entry='^[0-9]+; [0-9]+ [0-9]+'
{
    grep -E "$entry ([A-Z]+ )+public " "$WORK/contents" | grep -v ' DEFAULT ACL '
    grep -E "$entry TABLE DATA auth users " "$WORK/contents" || true
    grep -E "$entry TABLE DATA auth identities " "$WORK/contents" || true
} >"$WORK/wanted"
if grep -q ' TABLE DATA auth users ' "$WORK/wanted"; then
    [ "$(query --command "SELECT to_regclass('auth.users') IS NOT NULL")" = t ] ||
        fail "The backup has sign-in accounts, but this database has no auth.users table."
    [ "$(query --command "SELECT count(*) FROM auth.users")" = 0 ] ||
        fail "This database already has sign-in accounts. Restore into a new, empty one."
fi

# New tables get our default permissions (setup.sql), and a dump only ever adds to what a table
# has. Left on, they would give agent_app rights the migrations took away, such as changing the
# audit log. So they are suspended during the restore and put back in the same transaction.
defaults() { # the statement, and TO or FROM
    query --command "SELECT format('ALTER DEFAULT PRIVILEGES IN SCHEMA public %s %s ON %s %s %s;',
            '$1', a.privilege_type,
            CASE d.defaclobjtype WHEN 'r' THEN 'TABLES' WHEN 'S' THEN 'SEQUENCES'
                WHEN 'f' THEN 'FUNCTIONS' WHEN 'T' THEN 'TYPES' END,
            '$2', CASE a.grantee WHEN 0 THEN 'PUBLIC' ELSE quote_ident(pg_get_userbyid(a.grantee)) END)
        FROM pg_default_acl d, aclexplode(d.defaclacl) a
        WHERE d.defaclnamespace = 'public'::regnamespace
          AND d.defaclrole = current_user::regrole AND a.grantee <> d.defaclrole"
}
defaults REVOKE FROM >"$WORK/before.sql"
defaults GRANT TO >"$WORK/after.sql"

pg_restore --no-owner --use-list "$WORK/wanted" --file "$WORK/restore.sql" "$WORK/archive" ||
    fail "The backup could not be read. Nothing was changed."
query --single-transaction --output /dev/null --file "$WORK/before.sql" \
    --file "$WORK/restore.sql" --file "$WORK/after.sql" ||
    fail "The restore failed. Nothing was changed."
query --command "ANALYZE" 2>/dev/null
echo "Restored $(basename "$1")"

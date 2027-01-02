#!/usr/bin/env bash
# Writes one encrypted copy of the database to /backups, then removes copies older than KEEP_DAYS.
# Needs DATABASE_URL (the owner, "postgres") and BACKUP_PASSPHRASE. See docs/backups.md.
source "$(dirname "$0")/common.sh"

FOLDER=/backups
# The privacy policy promises that deleted data leaves the backups within 30 days.
KEEP_DAYS="${KEEP_DAYS:-28}"
[[ "$KEEP_DAYS" =~ ^[0-9]+$ ]] && [ "$KEEP_DAYS" -ge 1 ] || fail "KEEP_DAYS must be 1 or more."

use_database
sees_all_rows=$(query --command \
    "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user") ||
    fail "Cannot reach the database."
[ "$sees_all_rows" = t ] ||
    fail "This role is held back by row-level security, so its backup would miss rows. Use postgres."

shopt -s nullglob
ours="[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z.dump.gpg"
# shellcheck disable=SC2206 # the pattern is meant to match files
earlier=("$FOLDER"/ackgate-$ours)
# A mistyped passphrase would make a backup that nobody can open: compare with the newest one.
if [ "${#earlier[@]}" -gt 0 ]; then
    decrypt "${earlier[-1]}" >/dev/null 2>&1 ||
        fail "$(basename "${earlier[-1]}") was made with a different passphrase (or is damaged)."
fi

# Ackgate's own tables, and from Supabase's sign-in tables only the accounts themselves: sessions
# and one-time codes would let whoever opens the file sign in as somebody.
options=(--schema=public)
if [ "$(query --command "SELECT to_regclass('auth.users') IS NOT NULL")" = t ]; then
    options+=(--schema=auth)
    query --output "$WORK/skip" --command "SELECT format('--exclude-table=%I.%I', 'auth', relname)
        FROM pg_class WHERE relnamespace = 'auth'::regnamespace
          AND relkind IN ('r', 'p', 'v', 'm', 'f', 'S') AND relname NOT IN ('users', 'identities')"
    mapfile -t skip <"$WORK/skip"
    options+=(${skip[@]+"${skip[@]}"})
fi

file="$FOLDER/ackgate-$(date -u +%Y%m%dT%H%M%SZ).dump.gpg"
PARTIAL="$file.partial"
pg_dump --dbname "$DATABASE_URL" --format=custom --lock-wait-timeout=60s "${options[@]}" |
    encrypt >"$PARTIAL" || fail "The backup could not be made. Earlier backups are untouched."

# Only a file that opens again counts as a backup.
open_backup "$PARTIAL"
mv "$PARTIAL" "$file"
PARTIAL=""
echo "Saved $(basename "$file") ($(du -h "$file" | cut -f1))"

oldest_kept="$FOLDER/ackgate-$(date -u -d "$KEEP_DAYS days ago" +%Y%m%dT%H%M%SZ).dump.gpg"
for old in ${earlier[@]+"${earlier[@]}"}; do
    if [[ "$old" < "$oldest_kept" ]]; then
        rm -- "$old"
        echo "Removed $(basename "$old") (older than $KEEP_DAYS days)"
    fi
done

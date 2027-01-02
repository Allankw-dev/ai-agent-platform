# Shared by backup.sh, restore.sh and drill.sh, which run inside the official postgres image
# (it has pg_dump, psql and gpg). See docs/backups.md.
set -euo pipefail
umask 077

fail() {
    echo "STOPPED: $*" >&2
    exit 1
}

[ -n "${BACKUP_PASSPHRASE:-}" ] || fail "BACKUP_PASSPHRASE is not set."
[ "${#BACKUP_PASSPHRASE}" -ge 20 ] || fail "BACKUP_PASSPHRASE must have at least 20 characters."

WORK="$(mktemp -d)"
PARTIAL="" # a backup that is still being written
SERVER=""  # the drill's own database server
cleanup() {
    [ -z "$SERVER" ] || gosu postgres pg_ctl -D "$SERVER" -m immediate stop >/dev/null 2>&1 || true
    rm -rf "$WORK"
    [ -z "$PARTIAL" ] || rm -f "$PARTIAL"
}
trap cleanup EXIT

export GNUPGHOME="$WORK/gnupg"
mkdir "$GNUPGHOME"

# The passphrase goes in through a file descriptor, so it is never on a command line.
encrypt() {
    gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 --symmetric \
        --cipher-algo AES256 --s2k-digest-algo SHA512 --s2k-count 65011712 --compress-algo none \
        3<<<"$BACKUP_PASSPHRASE"
}
decrypt() { # file
    gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 --decrypt "$1" \
        3<<<"$BACKUP_PASSPHRASE"
}

# Turns an encrypted backup into $WORK/archive. gpg also proves that no byte of it has changed.
open_backup() { # file
    [ -f "$1" ] || fail "There is no file $1."
    decrypt "$1" >"$WORK/archive" 2>"$WORK/gpg.log" ||
        fail "Cannot open $1: the passphrase is wrong or the file is damaged."
    pg_restore --list "$WORK/archive" >"$WORK/contents" || fail "$1 is not a database backup."
    grep -q ' TABLE DATA public alembic_version ' "$WORK/contents" ||
        fail "$1 does not hold an Ackgate database."
}

# An address copied from our own settings may name the Python driver; libpq does not know it.
# Away from a local socket the connection must be encrypted, unless PGSSLMODE says otherwise.
use_database() {
    [ -n "${DATABASE_URL:-}" ] || fail "DATABASE_URL is not set."
    DATABASE_URL="${DATABASE_URL/#postgresql+psycopg:/postgresql:}"
    export PGSSLMODE="${PGSSLMODE:-require}" PGCONNECT_TIMEOUT=20
}
query() {
    psql --no-psqlrc --quiet --tuples-only --no-align --set ON_ERROR_STOP=1 \
        --dbname "$DATABASE_URL" "$@"
}

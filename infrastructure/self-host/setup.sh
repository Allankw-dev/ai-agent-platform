#!/usr/bin/env bash
# Makes .env, with new passwords and keys, for an Ackgate server. Run it once: docs/self-hosting.md.
#
#   bash setup.sh https://ackgate.example.com    # a server, with its own domain name
#   bash setup.sh http://localhost:8080          # trying it on this computer
set -euo pipefail
cd "$(dirname "$0")"

fail() {
    echo "STOPPED: $*" >&2
    exit 1
}

[ $# -eq 1 ] || fail "Say where it will run: bash setup.sh https://ackgate.example.com"
# Replacing it would lose the keys that open the database, the saved secrets and the backups.
[ ! -e .env ] || fail ".env exists already, so this server is set up. Nothing was changed."
docker info >/dev/null 2>&1 || fail "Docker is not running, or you may not use it."
docker compose version >/dev/null 2>&1 || fail "Docker Compose is missing."

echo "Building the server. The first time takes a few minutes..."
docker build --quiet -f ../../backend/Dockerfile.prod -t ackgate-api ../../backend >/dev/null

umask 077
trap 'rm -f .env.new' EXIT
docker run --rm ackgate-api python -m app.core.self_host "$1" >.env.new || fail "Nothing was set up."
mv .env.new .env

echo "Made $(pwd)/.env. Keep a copy of it somewhere else: it holds the only keys."
case "$1" in
    http://localhost*) echo "Next: docker compose up -d --build, then open $1" ;;
    *) echo "Next: fill in the mail server in .env, then: docker compose up -d --build" ;;
esac

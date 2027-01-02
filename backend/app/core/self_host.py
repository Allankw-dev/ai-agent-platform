"""Writes the settings for running Ackgate on a server of one's own (docs/self-hosting.md).

infrastructure/self-host/setup.sh runs this once and saves what it prints as `.env`:

    python -m app.core.self_host https://ackgate.example.com

Every password and key is made here, from the system's secure random source, so nobody has to
invent one and no two installations share one.
"""

import base64
import json
import re
import secrets
import sys
import uuid

from cryptography.hazmat.primitives.asymmetric import ec

from app.core.vault import generate_key

# A public name with at least one dot, whose last part starts with a letter (so not an IP address).
DOMAIN = re.compile(r"([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]")


class SetupError(ValueError):
    """The address cannot be used. The message says what to give instead."""


def _base64url(number: int) -> str:
    return base64.urlsafe_b64encode(number.to_bytes(32, "big")).rstrip(b"=").decode()


def _signing_key() -> str:
    """The key that signs sign-in tokens, in the form Supabase's Auth server reads."""
    private = ec.generate_private_key(ec.SECP256R1()).private_numbers()
    key = {
        "kty": "EC",
        "crv": "P-256",
        "alg": "ES256",
        "kid": str(uuid.uuid4()),
        "key_ops": ["sign", "verify"],
        "x": _base64url(private.public_numbers.x),
        "y": _base64url(private.public_numbers.y),
        "d": _base64url(private.private_value),
    }
    return json.dumps([key], separators=(",", ":"))


def _local_port(address: str) -> int | None:
    """The port of an http://localhost address, or None for any other address."""
    match = re.fullmatch(r"http://localhost(?::(\d{1,5}))?/?", address)
    if match is None:
        return None
    port = int(match[1] or 80)
    return port if 1 <= port <= 65535 else None


def _public_site(address: str) -> str:
    match = re.fullmatch(r"https://([^/]+)/?", address.lower())
    if match is None or not DOMAIN.fullmatch(match[1]):
        raise SetupError(
            "Give the address people will open, such as https://ackgate.example.com (https, a "
            "domain name, no port or path), or http://localhost:8080 to try it on this computer."
        )
    return f"https://{match[1]}"


def env_file(address: str) -> str:
    """The whole `.env` for an installation at this address."""
    port = _local_port(address)
    if port is None:
        site = _public_site(address)
        where = f"SITE_URL={site}\nPROXY_ADDRESS={site}\nCOMPOSE_FILE=compose.yml"
        mail = "SMTP_HOST=\nSMTP_PORT=587\nSMTP_USER=\nSMTP_PASSWORD=\nSMTP_FROM="
        mail_note = (
            "Your mail server. Ackgate does not start without one: people confirm their\n"
            "# address by email. Put a value with special characters in single quotes."
        )
    else:
        site = "http://localhost" if port == 80 else f"http://localhost:{port}"
        where = (
            f"SITE_URL={site}\nPROXY_ADDRESS=http://\nTRY_PORT={port}\n"
            "COMPOSE_PATH_SEPARATOR=,\nCOMPOSE_FILE=compose.yml,compose.try.yml"
        )
        mail = (
            "SMTP_HOST=mail\nSMTP_PORT=1025\nSMTP_USER=\nSMTP_PASSWORD=\n"
            "SMTP_FROM=ackgate@example.com"
        )
        mail_note = "Trying it out: no mail leaves this computer. Read it at http://localhost:8025."
    return f"""\
# Settings of this Ackgate server. They hold its passwords and keys: never share or commit them.
# Made by setup.sh; explained in docs/self-hosting.md. After a change: docker compose up -d --build

# --- Address ---
{where}

# --- Mail ---
# {mail_note}
{mail}

# --- People ---
# true: nobody can create a new account any more. Everyone who has one can still sign in.
DISABLE_SIGN_UP=false

# --- Who runs this server (shown on /privacy and /terms) ---
LEGAL_OPERATOR_NAME=
LEGAL_CONTACT_EMAIL=

# --- Passwords and keys ---
# Keep a copy of this file somewhere else. Without CREDENTIAL_ENCRYPTION_KEY the saved connection
# secrets cannot be read, and without BACKUP_PASSPHRASE no backup can be opened.
# The three database passwords are set when the database is first made: do not change them here.
POSTGRES_PASSWORD={secrets.token_hex(24)}
APP_DB_PASSWORD={secrets.token_hex(24)}
AUTH_DB_PASSWORD={secrets.token_hex(24)}
AUTH_JWT_SECRET={secrets.token_hex(32)}
AUTH_JWT_KEYS='{_signing_key()}'
CREDENTIAL_ENCRYPTION_KEY={generate_key()}
BACKUP_PASSPHRASE={secrets.token_hex(32)}
"""


def main() -> int:
    try:
        sys.stdout.write(env_file(sys.argv[1] if len(sys.argv) == 2 else ""))
    except SetupError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover - the command line of the function above
    raise SystemExit(main())

"""Signing and checking webhook deliveries (Phase 6D). Pure functions: nothing here stores a secret.

A sender signs each delivery with the webhook's secret and sends

    X-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>.<event id>.<raw body>")>
    X-Event-Id: <the event's id>

The event id is part of what is signed. Without that, someone who captured one delivery could send
it again within the time tolerance under a new event id and start a second run. The timestamp is
signed too, so an old delivery cannot be made to look fresh. Several `v1=` values may be sent (one
per secret, while a sender changes over); any one that matches is enough.

Checking is constant-time (`hmac.compare_digest`). Only `services/credentials.py` calls `matches`,
because only it can decrypt a webhook's secret.
"""

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

SIGNATURE_HEADER = "X-Signature"
EVENT_ID_HEADER = "X-Event-Id"
SECRET_PREFIX = "whsec_"  # noqa: S105 (the public start of every secret, so people can tell them apart)
SECRET_BYTES = 32
MAX_SIGNATURES = 5
MAX_HEADER_CHARS = 1000

# Letters, digits and . _ : - only, up to 128 characters. Enough for UUIDs and ids such as
# "evt_123", and nothing that could be mistaken for anything else in a log or a key.
EVENT_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_HEX_SIGNATURE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ParsedSignature:
    timestamp: int
    signatures: tuple[str, ...]


def new_secret() -> str:
    """A new signing secret: `whsec_` and 43 random URL-safe characters (32 random bytes)."""
    return SECRET_PREFIX + secrets.token_urlsafe(SECRET_BYTES)


def valid_event_id(value: str | None) -> bool:
    return value is not None and EVENT_ID.fullmatch(value) is not None


def compute(secret: str, timestamp: int, event_id: str, body: bytes) -> str:
    """The hex signature of one delivery."""
    message = f"{timestamp}.{event_id}.".encode("ascii") + body
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def header_value(secret: str, timestamp: int, event_id: str, body: bytes) -> str:
    """The whole X-Signature header for one delivery, as a sender would build it."""
    return f"t={timestamp},v1={compute(secret, timestamp, event_id, body)}"


def parse(header: str | None) -> ParsedSignature | None:
    """Read an X-Signature header. None for anything malformed (the caller answers 401)."""
    if not header or len(header) > MAX_HEADER_CHARS:
        return None
    timestamp: int | None = None
    found: list[str] = []
    for part in header.split(","):
        name, sep, value = part.strip().partition("=")
        if not sep:
            return None
        if name == "t":
            if timestamp is not None or not value.isdigit() or len(value) > 12:
                return None
            timestamp = int(value)
        elif name == "v1":
            if not _HEX_SIGNATURE.fullmatch(value):
                return None
            found.append(value)
        # Other schemes (v0, v2...) are ignored, so a sender can add one later without breaking.
    if timestamp is None or not found or len(found) > MAX_SIGNATURES:
        return None
    return ParsedSignature(timestamp=timestamp, signatures=tuple(found))


def fresh(timestamp: int, now: float, tolerance_seconds: int) -> bool:
    """Whether a delivery's time is within the tolerance of now, in either direction."""
    return abs(now - timestamp) <= tolerance_seconds


def matches(secret: str, parsed: ParsedSignature, event_id: str, body: bytes) -> bool:
    """Whether any presented signature is right. Compares every one, in constant time each."""
    expected = compute(secret, parsed.timestamp, event_id, body)
    ok = False
    for candidate in parsed.signatures:
        ok = hmac.compare_digest(expected, candidate) or ok
    return ok

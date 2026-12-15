"""Stand-ins for Supabase Auth and Google's Gemini API, for load tests only.

Never part of the product: it runs only in loadtest/compose.yml, a separate copy of the stack.
- Sign-in: publishes a key set and hands out tokens signed with it (any email, always confirmed).
- AI: answers generateContent after a delay like a real model's, sometimes fails the way a busy
  provider does, and asks for the Slack tool when the message says "[ask]".
"""

import asyncio
import base64
import os
import random
import time
import uuid
from collections import Counter
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

ISSUER = os.environ.get("FAKE_ISSUER", "http://fakes:9999/auth/v1")
DELAY_MIN = float(os.environ.get("FAKE_DELAY_MIN", "1.0"))
DELAY_MAX = float(os.environ.get("FAKE_DELAY_MAX", "3.0"))
ERROR_RATE = float(os.environ.get("FAKE_ERROR_RATE", "0.01"))
KID = "load-test"
KEY = ec.generate_private_key(ec.SECP256R1())
STATS: Counter[str] = Counter()


def _b64(number: int) -> str:
    return base64.urlsafe_b64encode(number.to_bytes(32, "big")).rstrip(b"=").decode()


async def jwks(_: Request) -> JSONResponse:
    numbers = KEY.public_key().public_numbers()
    key = {"kty": "EC", "crv": "P-256", "kid": KID, "alg": "ES256", "use": "sig",
           "x": _b64(numbers.x), "y": _b64(numbers.y)}
    return JSONResponse({"keys": [key]})


async def token(request: Request) -> JSONResponse:
    email = request.query_params["email"]
    now = int(time.time())
    claims = {
        "sub": str(uuid.uuid5(uuid.NAMESPACE_DNS, email)),
        "email": email,
        "iss": ISSUER,
        "aud": "authenticated",
        "role": "authenticated",
        "iat": now,
        "exp": now + 6 * 3600,
    }
    return JSONResponse({"token": jwt.encode(claims, KEY, algorithm="ES256", headers={"kid": KID})})


async def auth_user(request: Request) -> JSONResponse:
    raw = request.headers.get("authorization", "").removeprefix("Bearer ")
    claims = jwt.decode(
        raw, KEY.public_key(), algorithms=["ES256"], audience="authenticated", issuer=ISSUER
    )
    return JSONResponse(
        {"id": claims["sub"], "email": claims["email"], "email_confirmed_at": "2026-01-01T00:00:00Z"}
    )


def _slack_tool(body: dict[str, Any]) -> str | None:
    for group in body.get("tools") or []:
        for declaration in group.get("functionDeclarations") or []:
            if "slack" in declaration["name"]:
                return str(declaration["name"])
    return None


async def generate(request: Request) -> JSONResponse:
    body = await request.json()
    STATS["calls"] += 1
    await asyncio.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
    if random.random() < ERROR_RATE:
        STATS["errors"] += 1
        return JSONResponse({"error": {"code": 503, "message": "overloaded"}}, status_code=503)

    contents = body.get("contents") or []
    first = "".join(p.get("text", "") for p in (contents[0]["parts"] if contents else []))
    answered = any("functionResponse" in p for c in contents for p in c.get("parts", []))
    tool = _slack_tool(body)
    if "[ask]" in first and tool and not answered:
        STATS["tool_calls"] += 1
        parts = [{"functionCall": {"name": tool, "args": {
            "channel": "C0LOADTEST1", "text": "Today's sales are ready for review."}}}]
    else:
        parts = [{"text": "Done. Total sales today: KES 48,250 across 37 orders."}]
    usage = {"promptTokenCount": 600 + 40 * len(contents), "candidatesTokenCount": 60}
    return JSONResponse(
        {"candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}],
         "usageMetadata": usage}
    )


async def models(_: Request) -> JSONResponse:
    return JSONResponse({"models": [{
        "name": "models/gemini-load-test", "displayName": "Load test model",
        "supportedGenerationMethods": ["generateContent"], "inputTokenLimit": 1_000_000,
        "outputTokenLimit": 8192}]})


async def model_route(request: Request) -> JSONResponse:
    if request.method == "POST" and request.path_params["rest"].endswith(":generateContent"):
        return await generate(request)
    return JSONResponse({"error": {"code": 404, "message": "not found"}}, status_code=404)


async def stats(_: Request) -> JSONResponse:
    return JSONResponse(dict(STATS))


app = Starlette(routes=[
    Route("/auth/v1/.well-known/jwks.json", jwks),
    Route("/auth/v1/user", auth_user),
    Route("/token", token),
    Route("/v1beta/models", models),
    Route("/v1beta/models/{rest:path}", model_route, methods=["POST", "GET"]),
    Route("/stats", stats),
])

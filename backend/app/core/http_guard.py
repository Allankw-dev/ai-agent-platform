"""What every request and answer goes through before any route: a size limit, and headers that
tell browsers not to store, frame or reinterpret what the API sends.

Plain ASGI rather than Starlette's BaseHTTPMiddleware, so streamed answers (a run's live events)
are passed on as they come instead of being held back.
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_body

# Answers hold organization data. A shared computer's browser cache must not keep a copy.
HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    # Other sites may not load an answer through <img> or <script>. Only no-cors loads are
    # affected: the web app's calls are CORS requests and go through as before.
    (b"cross-origin-resource-policy", b"same-origin"),
]
NO_STORE = (b"cache-control", b"no-store")


class _TooLarge(Exception):
    pass


class HttpGuard:
    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        self.app = app
        self.max_body = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        started = False
        too_large = False

        async def send_guarded(message: Message) -> None:
            nonlocal started
            if too_large:
                # FastAPI turns a failed body read into its own "400 could not parse": answer with
                # what really happened instead, once, and drop the rest of that answer.
                if message["type"] == "http.response.start" and not started:
                    started = True
                    await self._refuse(send_raw)
                return
            if message["type"] == "http.response.start":
                started = True
                headers = list(message.get("headers", []))
                names = {name.lower() for name, _ in headers}
                headers += [h for h in HEADERS if h[0] not in names]
                if b"cache-control" not in names:
                    headers.append(NO_STORE)
                message = {**message, "headers": headers}
            await send(message)

        async def send_raw(message: Message) -> None:
            # The refusal, with the same headers as any other answer.
            if message["type"] == "http.response.start":
                headers = list(message["headers"]) + HEADERS + [NO_STORE]
                message = {**message, "headers": headers}
            await send(message)

        declared = dict(scope.get("headers", [])).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_body:
            return await self._refuse(send_raw)

        seen = 0

        async def receive_counted() -> Message:
            # A sender can leave the size out (chunked) or understate it: count what arrives.
            nonlocal seen, too_large
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.max_body:
                    too_large = True
                    raise _TooLarge
            return message

        try:
            await self.app(scope, receive_counted, send_guarded)
        except _TooLarge:
            if not started:
                started = True
                await self._refuse(send_raw)

    async def _refuse(self, send: Send) -> None:
        body = error_body(
            "request_too_large",
            f"The request is larger than the limit of {self.max_body // 1024} KB.",
        )
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"connection", b"close"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

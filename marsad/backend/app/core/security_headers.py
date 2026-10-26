"""Headers every HTTP response from the Mrsad API carries.

The API returns personal data (rosters, attendance, contact details) as JSON to a bearer-token
client, so a response must never be cached by anything between the two, sniffed into another
content type, framed, or leak its URL through a Referer. The SIS gets the same from `helmet`.

WebSocket connections are left alone: they carry no HTTP response body to protect, and their
origin check lives in `app/core/realtime/protocol.py`.
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

SECURITY_HEADERS: dict[bytes, bytes] = {
    b"x-content-type-options": b"nosniff",
    b"x-frame-options": b"DENY",
    b"content-security-policy": b"frame-ancestors 'none'",
    b"referrer-policy": b"no-referrer",
    b"cache-control": b"no-store",
}


class SecurityHeadersMiddleware:
    """Adds `SECURITY_HEADERS` to each response, leaving any header a route set itself."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers.extend(
                    (name, value) for name, value in SECURITY_HEADERS.items() if name not in present
                )
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)

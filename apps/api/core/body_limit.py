"""Refuse a request that is too large before it is read into memory or to disk."""

from __future__ import annotations

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class LimitBodySize:
    """413 when Content-Length is over the limit, 411 when a POST does not say its size.

    The server never passes on more bytes than Content-Length says, so checking it is enough.
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass small requests on and answer the others."""
        if scope["type"] == "http" and scope["method"] == "POST":
            length = dict(scope["headers"]).get(b"content-length", b"")
            if not length.isdigit():
                await JSONResponse({"detail": "Length required."}, 411)(scope, receive, send)
                return
            if int(length) > self.max_bytes:
                await JSONResponse({"detail": "Request too large."}, 413)(scope, receive, send)
                return
        await self.app(scope, receive, send)

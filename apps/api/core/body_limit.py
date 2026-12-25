"""Refuse a request that is too large, or sent by another website, before it is read."""

from __future__ import annotations

import re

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


class RefuseOtherSites:
    """403 for a POST that a browser sends from a page we do not know.

    CORS only hides the reply: without this, any website could make a visitor's browser start
    checks on the API running on that computer. Programs that are not browsers send no Origin.
    """

    def __init__(self, app: ASGIApp, origins: list[str], origin_regex: str) -> None:
        self.app = app
        self.origins = origins
        self.origin_regex = re.compile(origin_regex)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass on requests from our own pages and from programs."""
        if scope["type"] == "http" and scope["method"] == "POST":
            origin = dict(scope["headers"]).get(b"origin", b"").decode("latin-1")
            known = "*" in self.origins or origin in self.origins
            if origin and not known and not self.origin_regex.fullmatch(origin):
                await JSONResponse({"detail": "Origin not allowed."}, 403)(scope, receive, send)
                return
        await self.app(scope, receive, send)

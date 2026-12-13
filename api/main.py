"""FastAPI application (docs/SPEC.md §4, §7).

create_app(upload_dir: Path | None = None) -> FastAPI
    GET  /api/health            liveness + engine, rules and whitelist versions
    GET  /api/whitelist/meta    source, dates, entry count
    GET  /api/lookup?q=         LookupReport
    POST /api/scan              ScanReport (multipart field "file")
    /                           static files from config.WEB_DIR

Every response carries the security headers listed in SPEC §4. A global exception handler
returns {"error": {"code", "message_en", "message_ur"}} and never a traceback.
The scan runs in a worker thread with config.SCAN_TIMEOUT_SECONDS as the limit; a scan that
runs out of time is reported as UNREADABLE_APK (SPEC §4 has no separate timeout code).
The interactive API docs are disabled: they load scripts from a CDN (no-network rule).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api.errors import ApiError, error_response
from api.uploads import clean_upload_dir, prepare_upload_dir, receive_apk, remove_quietly
from qarzxray import __version__, config, scanner
from qarzxray.apk_parser import ApkError
from qarzxray.models import LookupReport, ScanReport

logger = logging.getLogger("qarzxray.api")

SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
API_EXTRA_HEADERS: dict[str, str] = {"Cache-Control": "no-store"}  # reports are private


class SecurityHeadersMiddleware:
    """Pure ASGI middleware: add SPEC §4 security headers to every HTTP response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_api = str(scope.get("path", "")).startswith("/api/")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
                if is_api:
                    for name, value in API_EXTRA_HEADERS.items():
                        headers[name] = value
            await send(message)

        await self.app(scope, receive, send_with_headers)


def create_app(upload_dir: Path | None = None) -> FastAPI:
    """Build the app. ``upload_dir`` defaults to config.UPLOAD_DIR (tests pass tmp_path)."""
    folder = Path(upload_dir) if upload_dir is not None else config.UPLOAD_DIR

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        prepare_upload_dir(folder)
        removed = clean_upload_dir(folder)
        if removed:
            logger.info("removed %d leftover upload(s) on startup", removed)
        scanner.get_whitelist()  # fail fast on a broken data file
        scanner.get_rules()
        yield
        clean_upload_dir(folder)

    app = FastAPI(
        title="Qarz X-Ray",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.add_middleware(SecurityHeadersMiddleware)

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.code)

    @app.exception_handler(Exception)
    async def _internal_error(request: Request, exc: Exception) -> JSONResponse:
        # Runs in Starlette's outermost middleware, outside SecurityHeadersMiddleware,
        # so the headers are added here explicitly.
        logger.error("unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        return error_response("INTERNAL", headers={**SECURITY_HEADERS, **API_EXTRA_HEADERS})

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", **scanner.versions()}

    @app.get("/api/whitelist/meta")
    def whitelist_meta() -> dict[str, Any]:
        return scanner.whitelist_meta()

    @app.get("/api/lookup")
    def lookup(q: str | None = None) -> LookupReport:
        try:
            return scanner.lookup(q or "")
        except scanner.EmptyQueryError as exc:
            raise ApiError(exc.code) from exc

    @app.post("/api/scan")
    async def scan(request: Request) -> ScanReport:
        path = await receive_apk(request, folder)
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(scanner.scan_apk, path), timeout=config.SCAN_TIMEOUT_SECONDS
            )
        except TimeoutError as exc:
            logger.warning("scan timed out after %s s", config.SCAN_TIMEOUT_SECONDS)
            raise ApiError("UNREADABLE_APK") from exc
        except ApkError as exc:
            raise ApiError(exc.code) from exc
        finally:
            remove_quietly(path)

    if config.WEB_DIR.is_dir():
        app.mount("/", StaticFiles(directory=config.WEB_DIR, html=True), name="web")

    return app

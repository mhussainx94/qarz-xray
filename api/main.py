"""FastAPI application (docs/SPEC.md §4, §7). Implemented in Phase 2.

create_app() -> FastAPI
    GET  /api/health            liveness + engine, rules and whitelist versions
    GET  /api/whitelist/meta    source, dates, entry count
    GET  /api/lookup?q=         LookupReport
    POST /api/scan              ScanReport (multipart field "file")
    /                           static files from config.WEB_DIR

Every response carries the security headers listed in SPEC §4. A global exception handler
returns {"error": {"code", "message_en", "message_ur"}} and never a traceback.
The scan runs in a worker thread with config.SCAN_TIMEOUT_SECONDS as the limit.
"""

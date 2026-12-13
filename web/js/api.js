// api.js — calls to /api/* (docs/SPEC.md §4). Built in Phase 3.
//
// lookup(query) -> LookupReport      GET  /api/lookup?q=
// scan(file)    -> ScanReport        POST /api/scan (multipart field "file")
// meta()        -> whitelist meta    GET  /api/whitelist/meta
//
// Use AbortController timeouts. Turn API errors ({error:{code,message_en,message_ur}})
// and network failures (offline, timeout) into one error object the UI can display.

export {};

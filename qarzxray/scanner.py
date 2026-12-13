"""Single entry point used by the API and the CLI (docs/SPEC.md §2.3, §2.4). Phase 2.

Public API:
    scan_apk(path: Path) -> ScanReport
    lookup(query: str) -> LookupReport      # detects name / play_url / package

Flow for scan_apk: parse_apk -> whitelist match (package) + impersonation check (label)
-> rules.evaluate -> verdict.decide -> ScanReport with ReportMeta (duration_ms, versions).

Loads the whitelist and the rules once and caches them. Contains no web or CLI code.
"""

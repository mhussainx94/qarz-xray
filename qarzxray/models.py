"""Domain models (docs/SPEC.md §3.4) — Pydantic v2. Implemented in Phase 1.

Models:
    AppInfo, Finding, Capability, WhitelistEntry, WhitelistMatch, Verdict,
    ScanReport, LookupReport, ReportMeta

Enumerations (str Enum):
    Tier            restricted | high | explain
    Level           RED | ORANGE | GREEN
    Reason          NOT_OFFICIAL_BUILD | IMPERSONATION | NOT_LISTED | LISTED_RISKY | LISTED_CLEAN
    WhitelistStatus LISTED | POSSIBLE_MATCH | NOT_LISTED
    QueryType       name | play_url | package

Rules:
    - Every user-facing text field comes in pairs: *_en and *_ur.
    - Reports carry schema_version = config.REPORT_SCHEMA_VERSION.
    - Models are the API's response schemas, so field names follow SPEC §3.4 and §4 exactly.
"""

"""SECP whitelist loading and matching (docs/SPEC.md §3.1, §3.3). Implemented in Phase 1.

Public API:
    load_whitelist(path: Path = config.WHITELIST_PATH) -> Whitelist      # meta + entries
    package_from_play_url(url: str) -> str | None
    lookup_by_package(whitelist, package: str) -> WhitelistMatch          # exact
    lookup_by_name(whitelist, name: str) -> WhitelistMatch                # names + aliases, fuzzy
    find_similar_app(whitelist, label: str) -> WhitelistEntry | None      # impersonation check

Rules:
    - APKs are matched by package ID only (ADR-7). Name similarity is used only to detect
      impersonation (config.IMPERSONATION_THRESHOLD).
    - Names and aliases (including Urdu) are compared case- and whitespace-insensitively
      with rapidfuzz; thresholds come from config.py.
    - package_from_play_url accepts play.google.com/store/apps/details?id=... with any extra
      query parameters, and returns None for anything else.
    - Validate the JSON with Pydantic on load and fail loudly on bad data.
"""

"""Bilingual result text (docs/SPEC.md §6.6, §6.8). Implemented in Phase 1.

Public API:
    verdict_text(level, reason, app_name: str | None = None,
                 similar_name: str | None = None) -> dict
        # title_en, title_ur, summary_en, summary_ur, advice_en (list), advice_ur (list)
    status_text(status, entry=None) -> dict
        # status_text_en, status_text_ur for name / link lookups

Rules:
    - This module is the single source of verdict, advice and lookup-status texts; the web
      client only displays what the API returns (SPEC §6.6).
    - Every string exists in English and Urdu; start from the copy deck in SPEC §6.8.
    - Never use any word in config.FORBIDDEN_WORDS (tested by TC-38).
"""

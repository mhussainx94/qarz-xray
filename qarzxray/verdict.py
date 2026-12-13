"""Verdict decision table and risk score (docs/SPEC.md §3.3). Implemented in Phase 1.

Public API:
    decide(app: AppInfo, match: WhitelistMatch, similar: WhitelistEntry | None,
           findings: list[Finding], capabilities: list[Capability]) -> Verdict

Rules:
    - Evaluate the six rows of the decision table top to bottom; the first match wins:
        1-2 NOT_OFFICIAL_BUILD, 3 IMPERSONATION, 4 NOT_LISTED, 5 LISTED_RISKY, 6 LISTED_CLEAN.
    - The score is banded so the meter always agrees with the colour; all weights and bands
      come from config.py.
    - Titles, summaries and advice come from explain.py — factual wording only.
"""

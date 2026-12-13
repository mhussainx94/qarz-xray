"""Permission rules engine (docs/SPEC.md §3.2). Implemented in Phase 1.

Public API:
    load_rules(path: Path = config.RULES_PATH) -> RuleSet
    normalize_permissions(permissions: Iterable[str]) -> list[str]
        # full "android.permission.X" names, de-duplicated, sorted
    evaluate(rules: RuleSet, permissions: Iterable[str])
        -> tuple[list[Finding], list[Capability], list[str]]
        # findings, capabilities, other_permissions

Rules:
    - Accept both "android.permission.X" and "X" (short form matched case-insensitively).
    - Permissions not in the rules file go to other_permissions and do not affect the verdict.
    - A capability fires when every permission in requires_all is present AND, if
      requires_any is given, at least one of those is present. Record triggered_by.
    - Validate the YAML on load: every permission rule and capability needs id, tier or
      severity, icon, title_en, title_ur, why_en, why_ur and a source that exists in sources.
"""

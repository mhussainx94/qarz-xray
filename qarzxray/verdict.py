"""Verdict decision table and risk score (docs/SPEC.md §3.3).

Public API:
    decide(app: AppInfo, match: WhitelistMatch, similar: WhitelistEntry | None,
           findings: list[Finding], capabilities: list[Capability]) -> Verdict
    decide_reason(app, match, similar, findings, capabilities) -> Reason
    risk_score(reason: Reason, findings, capabilities) -> int

Rules:
    - Evaluate the six rows of the decision table top to bottom; the first match wins:
        1-2 NOT_OFFICIAL_BUILD, 3 IMPERSONATION, 4 NOT_LISTED, 5 LISTED_RISKY, 6 LISTED_CLEAN.
    - "Package matches" means match.status is LISTED with an entry (an exact package lookup).
    - The score is banded so the meter always agrees with the colour; all weights and bands
      come from config.py.
    - Titles, summaries and advice come from explain.py — factual wording only.
"""

from __future__ import annotations

from qarzxray import config
from qarzxray.explain import REASON_LEVEL, verdict_text
from qarzxray.models import (
    AppInfo,
    Capability,
    Finding,
    Level,
    Reason,
    Tier,
    Verdict,
    WhitelistEntry,
    WhitelistMatch,
    WhitelistStatus,
)


def _listed_entry(match: WhitelistMatch) -> WhitelistEntry | None:
    if match.status == WhitelistStatus.LISTED and match.entry is not None:
        return match.entry
    return None


def _cert_mismatch(app: AppInfo, entry: WhitelistEntry) -> bool:
    """Row 1: the entry lists official certificates and none of the APK's match."""
    if not entry.signing_cert_sha256:
        return False
    return not set(app.cert_sha256) & set(entry.signing_cert_sha256)


def _count(findings: list[Finding], tier: Tier) -> int:
    return sum(1 for f in findings if f.tier == tier)


def decide_reason(
    app: AppInfo,
    match: WhitelistMatch,
    similar: WhitelistEntry | None,
    findings: list[Finding],
    capabilities: list[Capability],
) -> Reason:
    """Apply the decision table (SPEC §3.3), top to bottom."""
    entry = _listed_entry(match)
    if entry is not None:
        if _cert_mismatch(app, entry):  # row 1
            return Reason.NOT_OFFICIAL_BUILD
        if not app.signed:  # row 2
            return Reason.NOT_OFFICIAL_BUILD
    else:
        if similar is not None:  # row 3
            return Reason.IMPERSONATION
        return Reason.NOT_LISTED  # row 4
    risky = any(f.tier in (Tier.RESTRICTED, Tier.HIGH) for f in findings) or bool(capabilities)
    return Reason.LISTED_RISKY if risky else Reason.LISTED_CLEAN  # rows 5-6


def risk_score(reason: Reason, findings: list[Finding], capabilities: list[Capability]) -> int:
    """Banded 0-100 score: GREEN 0-29, ORANGE 30-69, RED 70-100 (SPEC §3.3)."""
    r = _count(findings, Tier.RESTRICTED)
    h = _count(findings, Tier.HIGH)
    e = _count(findings, Tier.EXPLAIN)
    c = len(capabilities)
    level = REASON_LEVEL[reason]

    if level == Level.GREEN:
        return min(config.GREEN_MAX, config.GREEN_EXPLAIN_WEIGHT * e)
    if level == Level.ORANGE:
        w = config.ORANGE_WEIGHTS
        raw = config.ORANGE_MIN + w["restricted"] * r + w["high"] * h + w["capability"] * c
        return min(config.ORANGE_MAX, raw)
    w = config.RED_WEIGHTS
    raw = config.RED_MIN + w["restricted"] * r + w["high"] * h + w["capability"] * c
    score = min(config.RED_MAX, raw)
    if reason in (Reason.IMPERSONATION, Reason.NOT_OFFICIAL_BUILD):
        score = max(config.IMPERSONATION_MIN_SCORE, score)
    return score


def decide(
    app: AppInfo,
    match: WhitelistMatch,
    similar: WhitelistEntry | None,
    findings: list[Finding],
    capabilities: list[Capability],
) -> Verdict:
    """The full verdict: level, reason code, banded score and bilingual texts."""
    reason = decide_reason(app, match, similar, findings, capabilities)
    level = REASON_LEVEL[reason]
    entry = _listed_entry(match)
    texts = verdict_text(
        level,
        reason,
        app_name=entry.app_name if entry is not None else None,
        similar_name=similar.app_name if similar is not None else None,
        secp_restricted=_count(findings, Tier.RESTRICTED) > 0,
    )
    return Verdict(
        level=level,
        reason=reason,
        score=risk_score(reason, findings, capabilities),
        **texts,
    )

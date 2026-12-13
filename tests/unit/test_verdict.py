"""Verdict decision table and banded risk score (SPEC §3.3, TEST_PLAN §5.4).

AppInfo objects are built directly; no APK is parsed.
"""

from __future__ import annotations

import hashlib

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from qarzxray import config
from qarzxray.models import (
    AppInfo,
    Level,
    Reason,
    WhitelistMatch,
    WhitelistStatus,
)
from qarzxray.rules import evaluate
from qarzxray.verdict import decide, decide_reason, risk_score
from qarzxray.whitelist import find_similar_app, lookup_by_package

TEST_LENDER_CERT = "5A1F0C3E9B7D24E6A8C1F05B3D7E9A2C4F6B8D0E1A3C5E7F9B2D4F6A8C0E2B4D"
OTHER_CERT = hashlib.sha256(b"debug key").hexdigest().upper()

BANDS = {
    Level.GREEN: (0, config.GREEN_MAX),
    Level.ORANGE: (config.ORANGE_MIN, config.ORANGE_MAX),
    Level.RED: (config.RED_MIN, config.RED_MAX),
}


def make_app(
    package: str = "pk.unknown.app",
    label: str | None = "Some App",
    permissions: list[str] | None = None,
    signed: bool = True,
    certs: list[str] | None = None,
) -> AppInfo:
    return AppInfo(
        package=package,
        label=label,
        version_name="1.0",
        version_code=1,
        min_sdk=24,
        target_sdk=34,
        permissions=permissions or [],
        sha256="0" * 64,
        signed=signed,
        cert_sha256=[OTHER_CERT] if certs is None else certs,
    )


def run(app: AppInfo, whitelist, rules):
    """The scan pipeline without the parser (what scanner.scan_apk will do)."""
    match = lookup_by_package(whitelist, app.package)
    similar = (
        None if match.status == WhitelistStatus.LISTED else find_similar_app(whitelist, app.label)
    )
    findings, capabilities, _ = evaluate(rules, app.permissions)
    return decide(app, match, similar, findings, capabilities), similar


def in_band(level: Level, score: int) -> bool:
    low, high = BANDS[level]
    return low <= score <= high


# --------------------------------------------------------------------------- rows 5-6


def test_tc29_listed_clean_is_green(whitelist, rules, load_fixture) -> None:
    app = make_app("pk.demo.cash", permissions=load_fixture("perms_clean.json")["permissions"])
    verdict, _ = run(app, whitelist, rules)
    assert (verdict.level, verdict.reason) == (Level.GREEN, Reason.LISTED_CLEAN)
    assert in_band(Level.GREEN, verdict.score)
    assert verdict.score == 2 * config.GREEN_EXPLAIN_WEIGHT  # CAMERA + coarse location


def test_tc30_listed_contacts_is_orange(whitelist, rules, load_fixture) -> None:
    app = make_app("pk.demo.cash", permissions=load_fixture("perms_contacts.json")["permissions"])
    verdict, _ = run(app, whitelist, rules)
    assert (verdict.level, verdict.reason) == (Level.ORANGE, Reason.LISTED_RISKY)
    assert in_band(Level.ORANGE, verdict.score)
    assert verdict.score == 30 + 8 + 6  # R=1, C=1 (upload_contacts)
    assert verdict.title_en == "Approved, but asks for access SECP restricts"


def test_listed_with_only_high_tier_does_not_cite_secp(whitelist, rules) -> None:
    app = make_app("pk.demo.cash", permissions=["android.permission.READ_SMS"])
    verdict, _ = run(app, whitelist, rules)
    assert verdict.reason == Reason.LISTED_RISKY
    assert "SECP" not in verdict.title_en


def test_listed_with_only_capability_is_risky(whitelist, rules) -> None:
    app = make_app("pk.demo.cash", permissions=["SYSTEM_ALERT_WINDOW"])
    findings, capabilities, _ = evaluate(rules, app.permissions)
    assert (
        decide_reason(app, lookup_by_package(whitelist, app.package), None, [], capabilities)
        == Reason.LISTED_RISKY
    )


# --------------------------------------------------------------------------- rows 3-4


def test_tc31_unlisted_harasser_is_red(whitelist, rules, load_fixture) -> None:
    app = make_app(
        "pk.fast.qarz", "FastQarz Demo", load_fixture("perms_harasser.json")["permissions"]
    )
    verdict, _ = run(app, whitelist, rules)
    assert (verdict.level, verdict.reason) == (Level.RED, Reason.NOT_LISTED)
    assert verdict.score == config.RED_MAX
    assert verdict.advice_en[0] == "Don't install this app."


def test_tc32_unlisted_no_permissions_is_red(whitelist, rules) -> None:
    verdict, _ = run(make_app("pk.fast.qarz", "FastQarz Demo", []), whitelist, rules)
    assert (verdict.level, verdict.reason) == (Level.RED, Reason.NOT_LISTED)
    assert verdict.score == config.RED_MIN


def test_unlisted_without_label_is_not_listed(whitelist, rules) -> None:
    verdict, _ = run(make_app("pk.fast.qarz", None), whitelist, rules)
    assert verdict.reason == Reason.NOT_LISTED


def test_tc33_lookalike_label_is_impersonation(whitelist, rules) -> None:
    verdict, similar = run(make_app("pk.other.lender", "Test Lendr"), whitelist, rules)
    assert (verdict.level, verdict.reason) == (Level.RED, Reason.IMPERSONATION)
    assert similar is not None and similar.app_name == "Test Lender"
    assert verdict.score >= config.IMPERSONATION_MIN_SCORE
    assert verdict.title_en == "Looks like Test Lender, but it is not the official app"


# --------------------------------------------------------------------------- rows 1-2


def test_tc34_wrong_certificate_is_not_official_build(whitelist, rules) -> None:
    app = make_app("pk.test.lender", "Test Lender", certs=[OTHER_CERT])
    verdict, _ = run(app, whitelist, rules)
    assert (verdict.level, verdict.reason) == (Level.RED, Reason.NOT_OFFICIAL_BUILD)
    assert verdict.score >= config.IMPERSONATION_MIN_SCORE
    assert "Test Lender" in verdict.title_en


def test_matching_certificate_passes_row_1(whitelist, rules) -> None:
    app = make_app("pk.test.lender", certs=[OTHER_CERT, TEST_LENDER_CERT])
    verdict, _ = run(app, whitelist, rules)
    assert verdict.reason == Reason.LISTED_CLEAN


def test_unsigned_with_cert_on_file_is_not_official_build(whitelist, rules) -> None:
    app = make_app("pk.test.lender", signed=False, certs=[])
    assert run(app, whitelist, rules)[0].reason == Reason.NOT_OFFICIAL_BUILD


def test_tc35_unsigned_listed_package_is_not_official_build(whitelist, rules) -> None:
    app = make_app("pk.demo.cash", "Demo Cash", signed=False, certs=[])
    verdict, _ = run(app, whitelist, rules)
    assert (verdict.level, verdict.reason) == (Level.RED, Reason.NOT_OFFICIAL_BUILD)


def test_tc36_signed_without_cert_on_file_skips_cert_check(whitelist, rules) -> None:
    app = make_app("pk.demo.cash", "Demo Cash", signed=True, certs=[OTHER_CERT])
    verdict, _ = run(app, whitelist, rules)
    assert verdict.level != Level.RED
    assert verdict.reason == Reason.LISTED_CLEAN


def test_listed_package_ignores_lookalike_check(whitelist, rules) -> None:
    """Row 3 applies only when the package does not match."""
    app = make_app("pk.demo.cash", "Test Lender")
    match = lookup_by_package(whitelist, app.package)
    similar = find_similar_app(whitelist, app.label)
    assert decide_reason(app, match, similar, [], []) == Reason.LISTED_CLEAN


def test_possible_match_status_counts_as_not_listed(whitelist) -> None:
    match = WhitelistMatch(status=WhitelistStatus.POSSIBLE_MATCH, entry=whitelist.entries[0])
    assert decide_reason(make_app(), match, None, [], []) == Reason.NOT_LISTED


# --------------------------------------------------------------------------- score


@pytest.mark.parametrize("reason", list(Reason))
def test_score_with_nothing_found(reason: Reason) -> None:
    expected = {
        Reason.LISTED_CLEAN: 0,
        Reason.LISTED_RISKY: config.ORANGE_MIN,
        Reason.NOT_LISTED: config.RED_MIN,
        Reason.IMPERSONATION: config.IMPERSONATION_MIN_SCORE,
        Reason.NOT_OFFICIAL_BUILD: config.IMPERSONATION_MIN_SCORE,
    }
    assert risk_score(reason, [], []) == expected[reason]


def test_scores_are_capped(rules) -> None:
    everything = [r.permission for r in rules.permissions] + ["android.permission.INTERNET"]
    findings, capabilities, _ = evaluate(rules, everything)
    assert (
        risk_score(Reason.LISTED_CLEAN, findings, capabilities) == 4 * config.GREEN_EXPLAIN_WEIGHT
    )
    assert risk_score(Reason.LISTED_CLEAN, findings * 2, []) == config.GREEN_MAX  # 8 explain
    assert risk_score(Reason.LISTED_RISKY, findings, capabilities) == config.ORANGE_MAX
    assert risk_score(Reason.NOT_LISTED, findings, capabilities) == config.RED_MAX


# --------------------------------------------------------------------------- TC-37 property

EXTRA_PERMISSIONS = [
    "android.permission.INTERNET",
    "com.vendor.permission.CUSTOM",
]


@settings(max_examples=200, deadline=None)
@given(
    picks=st.lists(st.integers(min_value=0, max_value=40), max_size=30),
    package=st.sampled_from(["pk.test.lender", "pk.demo.cash", "pk.sample.pay", "pk.other.app"]),
    label=st.sampled_from([None, "Test Lendr", "Demo Cash", "Quick Paisa", "ڈیمو کیش"]),
    signed=st.booleans(),
    official_cert=st.booleans(),
)
def test_tc37_score_always_within_level_band(
    whitelist, rules, picks, package, label, signed, official_cert
) -> None:
    pool = [r.permission for r in rules.permissions] + EXTRA_PERMISSIONS
    permissions = [pool[i % len(pool)] for i in picks]
    certs = [TEST_LENDER_CERT if official_cert else OTHER_CERT] if signed else []
    app = make_app(package, label, permissions, signed=signed, certs=certs)
    verdict, _ = run(app, whitelist, rules)
    assert in_band(verdict.level, verdict.score)
    if verdict.reason in (Reason.IMPERSONATION, Reason.NOT_OFFICIAL_BUILD):
        assert verdict.score >= config.IMPERSONATION_MIN_SCORE


# --------------------------------------------------------------------------- TC-40


def test_tc40_same_input_same_verdict(whitelist, rules, load_fixture) -> None:
    perms = load_fixture("perms_harasser.json")["permissions"]
    first = run(make_app("pk.other.lender", "Test Lendr", perms), whitelist, rules)
    second = run(make_app("pk.other.lender", "Test Lendr", list(reversed(perms))), whitelist, rules)
    assert first[0].model_dump() == second[0].model_dump()
    assert evaluate(rules, perms) == evaluate(rules, list(reversed(perms)))

"""Scanner entry points (SPEC §2.3, §2.4): lookup and scan_apk orchestration.

The androguard layer is mocked (mock_manifest); the real archive checks still run.
"""

from __future__ import annotations

import json

import pytest

from qarzxray import __version__, config, scanner
from qarzxray.apk_parser import NotAnApkError, UnreadableApkError
from qarzxray.models import (
    AppInfo,
    Level,
    LookupReport,
    QueryType,
    Reason,
    ScanReport,
    WhitelistStatus,
)

pytestmark = pytest.mark.usefixtures("fake_whitelist")


# --------------------------------------------------------------------------- query detection


@pytest.mark.parametrize(
    ("query", "expected_type", "expected_value"),
    [
        ("Test Lender", QueryType.NAME, "Test Lender"),
        ("  pk.test.lender  ", QueryType.PACKAGE, "pk.test.lender"),
        (
            "https://play.google.com/store/apps/details?id=pk.test.lender&hl=en&gl=PK",
            QueryType.PLAY_URL,
            "pk.test.lender",
        ),
        ("play.google.com/store/apps/details?id=pk.demo.cash", QueryType.PLAY_URL, "pk.demo.cash"),
        ("https://example.com/app", QueryType.NAME, "https://example.com/app"),
        ("https://play.google.com/store/apps/details?x=1", QueryType.NAME, None),
        ("ڈیمو کیش", QueryType.NAME, "ڈیمو کیش"),
    ],
)
def test_detect_query(query, expected_type, expected_value):
    query_type, value = scanner.detect_query(query)
    assert query_type == expected_type
    assert value == (expected_value or query.strip())


@pytest.mark.parametrize("query", ["", "   ", "\n\t", None])
def test_blank_query_raises_empty_query(query):
    with pytest.raises(scanner.EmptyQueryError) as info:
        scanner.lookup(query)
    assert info.value.code == "EMPTY_QUERY"


def test_long_query_is_cut():
    report = scanner.lookup("x" * (config.MAX_QUERY_CHARS * 5))
    assert len(report.query) == config.MAX_QUERY_CHARS
    assert report.whitelist.status == WhitelistStatus.NOT_LISTED


# --------------------------------------------------------------------------- lookup


def test_lookup_name_listed():
    report = scanner.lookup("  test LENDER ")
    assert isinstance(report, LookupReport)
    assert report.kind == "lookup"
    assert report.query == "test LENDER"
    assert report.query_type == QueryType.NAME
    assert report.whitelist.status == WhitelistStatus.LISTED
    assert report.whitelist.entry.package_id == "pk.test.lender"
    assert "Test Lender" in report.status_text_en
    assert report.status_text_ur


def test_lookup_name_possible_match_and_not_listed():
    possible = scanner.lookup("Tst Lendr")
    assert possible.whitelist.status == WhitelistStatus.POSSIBLE_MATCH
    assert "Test Lender" in [e.app_name for e in possible.whitelist.suggestions]
    missing = scanner.lookup("Quick Paisa Now")
    assert missing.whitelist.status == WhitelistStatus.NOT_LISTED


def test_lookup_play_url_and_package():
    url = scanner.lookup("https://play.google.com/store/apps/details?id=pk.test.lender&hl=en")
    assert url.query_type == QueryType.PLAY_URL
    assert url.whitelist.status == WhitelistStatus.LISTED
    package = scanner.lookup("pk.test.lender")
    assert package.query_type == QueryType.PACKAGE
    assert package.whitelist.status == WhitelistStatus.LISTED
    unknown = scanner.lookup("pk.unknown.app")
    assert unknown.whitelist.status == WhitelistStatus.NOT_LISTED


def test_lookup_meta():
    report = scanner.lookup("Sample Pay")
    assert report.meta.engine_version == __version__
    assert report.meta.rules_version == scanner.get_rules().version
    assert str(report.meta.whitelist_as_of) == "2026-01-01"
    assert report.meta.duration_ms >= 0
    assert report.meta.generated_at.tzinfo is not None


# --------------------------------------------------------------------------- scan


def test_scan_listed_clean(tmp_path, apk_files, mock_manifest):
    mock_manifest("listed_clean")
    report = scanner.scan_apk(apk_files.with_manifest(tmp_path))
    assert isinstance(report, ScanReport)
    assert report.kind == "apk_scan"
    assert report.verdict.level == Level.GREEN
    assert report.verdict.reason == Reason.LISTED_CLEAN
    assert report.whitelist.status == WhitelistStatus.LISTED
    assert report.whitelist.similar_to is None
    assert "android.permission.INTERNET" in report.other_permissions
    assert len(report.app.sha256) == 64


def test_scan_listed_risky(tmp_path, apk_files, mock_manifest):
    mock_manifest("listed_risky")
    report = scanner.scan_apk(apk_files.with_manifest(tmp_path))
    assert report.verdict.level == Level.ORANGE
    assert report.verdict.reason == Reason.LISTED_RISKY
    assert [f.id for f in report.findings] == ["READ_CONTACTS"]
    assert [c.id for c in report.capabilities] == ["upload_contacts"]


def test_scan_unlisted(tmp_path, apk_files, mock_manifest):
    mock_manifest("unlisted_harasser")
    report = scanner.scan_apk(apk_files.with_manifest(tmp_path))
    assert report.verdict.level == Level.RED
    assert report.verdict.reason == Reason.NOT_LISTED
    assert report.whitelist.status == WhitelistStatus.NOT_LISTED
    assert report.whitelist.similar_to is None
    assert report.verdict.score >= config.RED_MIN


def test_scan_impersonation_sets_similar_to(tmp_path, apk_files, mock_manifest):
    mock_manifest("impersonator")
    report = scanner.scan_apk(apk_files.with_manifest(tmp_path))
    assert report.verdict.reason == Reason.IMPERSONATION
    assert report.whitelist.similar_to.app_name == "Test Lender"
    assert report.verdict.score >= config.IMPERSONATION_MIN_SCORE


def test_scan_repack_not_official_build(tmp_path, apk_files, mock_manifest):
    mock_manifest("repack")
    report = scanner.scan_apk(apk_files.with_manifest(tmp_path))
    assert report.verdict.reason == Reason.NOT_OFFICIAL_BUILD
    assert "Test Lender" in report.verdict.title_en


def test_scan_is_deterministic(tmp_path, apk_files, mock_manifest):
    """TC-40 through the scanner: same input, same report except meta timings."""
    mock_manifest("unlisted_harasser")
    path = apk_files.with_manifest(tmp_path)
    first = scanner.scan_apk(path).model_dump(mode="json", exclude={"meta"})
    second = scanner.scan_apk(path).model_dump(mode="json", exclude={"meta"})
    assert first == second


def test_scan_errors_propagate(bad_apks, tmp_path, apk_files):
    with pytest.raises(NotAnApkError):
        scanner.scan_apk(bad_apks["not_apk"])
    with pytest.raises(UnreadableApkError):
        scanner.scan_apk(apk_files.with_manifest(tmp_path))  # androguard not mocked


def test_scan_app_without_apk(load_fixture):
    app = AppInfo(**load_fixture("appinfo_listed_risky.json"))
    report = scanner.scan_app(app)
    assert report.verdict.reason == Reason.LISTED_RISKY
    assert report.app == app


def test_report_is_json_serialisable(load_fixture):
    report = scanner.scan_app(AppInfo(**load_fixture("appinfo_impersonator.json")))
    data = json.loads(report.model_dump_json())
    assert ScanReport.model_validate(data) == report


# --------------------------------------------------------------------------- cache + info


def test_whitelist_and_rules_are_cached():
    assert scanner.get_whitelist() is scanner.get_whitelist()
    assert scanner.get_rules() is scanner.get_rules()
    first = scanner.get_whitelist()
    scanner.clear_cache()
    assert scanner.get_whitelist() is not first


def test_versions_and_whitelist_meta():
    info = scanner.versions()
    assert info["engine_version"] == __version__
    assert info["rules_version"]
    meta = scanner.whitelist_meta()
    assert meta["count"] == 3
    assert meta["source_url"].startswith("https://")
    assert str(meta["as_of"]) == "2026-01-01"

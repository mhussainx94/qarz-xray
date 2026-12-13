"""Whitelist loading, Play-URL parsing, lookups and impersonation (TEST_PLAN §5.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from qarzxray import config
from qarzxray.models import WhitelistStatus
from qarzxray.whitelist import (
    WhitelistError,
    find_similar_app,
    is_package_id,
    load_whitelist,
    lookup_by_name,
    lookup_by_package,
    name_score,
    normalize_name,
    package_from_play_url,
)

# --------------------------------------------------------------------------- loading


def test_fixture_whitelist_loads(whitelist) -> None:
    assert [e.app_name for e in whitelist.entries] == ["Test Lender", "Demo Cash", "Sample Pay"]
    assert whitelist.meta.as_of.isoformat() == "2026-01-01"


def test_shipped_whitelist_is_valid() -> None:
    wl = load_whitelist(config.WHITELIST_PATH)
    assert wl.meta.source_url.startswith("https://www.secp.gov.pk/")


def test_missing_file_fails_loudly(tmp_path: Path) -> None:
    with pytest.raises(WhitelistError, match="cannot read"):
        load_whitelist(tmp_path / "nope.json")


def test_bad_json_fails_loudly(tmp_path: Path) -> None:
    path = tmp_path / "wl.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(WhitelistError, match="cannot read"):
        load_whitelist(path)


def test_bad_entry_fails_loudly(tmp_path: Path, load_fixture) -> None:
    data = load_fixture("whitelist_fake.json")
    data["entries"][0]["category"] = "unknown"
    path = tmp_path / "wl.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(WhitelistError, match="invalid whitelist"):
        load_whitelist(path)


# --------------------------------------------------------------------------- Play URLs


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        # TC-07
        (
            "https://play.google.com/store/apps/details?id=pk.test.lender&hl=en&gl=PK",
            "pk.test.lender",
        ),
        ("https://play.google.com/store/apps/details?hl=ur&id=pk.demo.cash", "pk.demo.cash"),
        ("http://PLAY.google.com/store/apps/details/?id=pk.sample.pay", "pk.sample.pay"),
        ("play.google.com/store/apps/details?id=pk.test.lender", "pk.test.lender"),
        ("  https://play.google.com/store/apps/details?id=pk.test.lender  ", "pk.test.lender"),
        # TC-09: anything else is None, never an exception
        ("https://example.com/app", None),
        ("https://example.com/store/apps/details?id=pk.test.lender", None),
        ("https://play.google.com/store/apps/details", None),
        ("https://play.google.com/store/apps/details?id=", None),
        ("https://play.google.com/store/apps/details?id=not a package", None),
        ("https://play.google.com/store/apps/details?id=a.b&id=c.d", None),
        ("https://play.google.com/store/apps/dev?id=123", None),
        ("ftp://play.google.com/store/apps/details?id=pk.test.lender", None),
        ("https://play.google.com.evil.example/store/apps/details?id=pk.test.lender", None),
        ("http://[::1", None),
        ("", None),
        ("Test Lender", None),
    ],
)
def test_package_from_play_url(url: str, expected: str | None) -> None:
    assert package_from_play_url(url) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("pk.test.lender", True),
        ("com.example_app.v2", True),
        ("Test Lender", False),
        ("pk", False),
        ("pk..x", False),
        ("1pk.x", False),
        ("pk.1x", False),
    ],
)
def test_is_package_id(text: str, expected: bool) -> None:
    assert is_package_id(text) is expected


# --------------------------------------------------------------------------- scoring


def test_normalize_name() -> None:
    assert normalize_name("  Test   LENDER! ") == "test lender"
    assert normalize_name("ڈیمو  کیش۔") == "ڈیمو کیش"


def test_name_score_properties() -> None:
    assert name_score("Test Lender", "test lender") == 100.0
    assert name_score("Lender Test", "Test Lender") == 100.0  # word order ignored
    assert name_score("", "Test Lender") == 0.0
    assert name_score("!!!", "Test Lender") == 0.0


# --------------------------------------------------------------------------- lookups


def test_tc01_exact_name_is_listed(whitelist) -> None:
    match = lookup_by_name(whitelist, "Test Lender")
    assert match.status == WhitelistStatus.LISTED
    assert match.score >= config.NAME_MATCH_THRESHOLD
    assert match.entry is not None and match.entry.package_id == "pk.test.lender"
    assert match.suggestions == []


def test_tc02_case_and_space_insensitive(whitelist) -> None:
    match = lookup_by_name(whitelist, "  test LENDER  ")
    assert match.status == WhitelistStatus.LISTED
    assert match.entry is not None and match.entry.app_name == "Test Lender"


def test_tc03_misspelling_is_possible_match(whitelist) -> None:
    match = lookup_by_name(whitelist, "Tst Lendr")
    assert match.status == WhitelistStatus.POSSIBLE_MATCH
    assert config.NAME_SUGGEST_THRESHOLD <= match.score < config.NAME_MATCH_THRESHOLD
    assert match.entry is None
    assert 1 <= len(match.suggestions) <= config.MAX_SUGGESTIONS
    assert "Test Lender" in [s.app_name for s in match.suggestions]


def test_tc04_unknown_name_not_listed(whitelist) -> None:
    match = lookup_by_name(whitelist, "Quick Paisa Now")
    assert match.status == WhitelistStatus.NOT_LISTED
    assert match.score < config.NAME_SUGGEST_THRESHOLD
    assert match.entry is None
    assert match.suggestions == []


def test_tc06_urdu_alias_is_listed(whitelist) -> None:
    match = lookup_by_name(whitelist, "ڈیمو کیش")
    assert match.status == WhitelistStatus.LISTED
    assert match.entry is not None and match.entry.app_name == "Demo Cash"


def test_tc07_play_url_lookup(whitelist) -> None:
    package = package_from_play_url(
        "https://play.google.com/store/apps/details?id=pk.test.lender&hl=en&gl=PK"
    )
    assert package == "pk.test.lender"
    match = lookup_by_package(whitelist, package)
    assert match.status == WhitelistStatus.LISTED
    assert match.score == 100.0


def test_tc08_bare_package_lookup(whitelist) -> None:
    assert is_package_id("pk.test.lender")
    match = lookup_by_package(whitelist, "pk.test.lender")
    assert match.status == WhitelistStatus.LISTED
    assert match.entry is not None and match.entry.app_name == "Test Lender"
    assert lookup_by_package(whitelist, " PK.Test.Lender ").status == WhitelistStatus.LISTED


def test_unknown_package_not_listed(whitelist) -> None:
    match = lookup_by_package(whitelist, "pk.unknown.app")
    assert match.status == WhitelistStatus.NOT_LISTED
    assert match.entry is None


def test_tc09_non_play_url_as_name_does_not_crash(whitelist) -> None:
    for query in ("https://example.com/app", "https://play.google.com/store/apps/details?x"):
        assert package_from_play_url(query) is None
        assert lookup_by_name(whitelist, query).status == WhitelistStatus.NOT_LISTED


def test_entries_without_package_never_match(whitelist) -> None:
    wl = whitelist.model_copy(deep=True)
    wl.entries[0].package_id = None
    assert lookup_by_package(wl, "pk.test.lender").status == WhitelistStatus.NOT_LISTED


def test_empty_whitelist(whitelist) -> None:
    wl = whitelist.model_copy(update={"entries": []})
    assert lookup_by_name(wl, "Test Lender").status == WhitelistStatus.NOT_LISTED
    assert find_similar_app(wl, "Test Lender") is None


def test_suggestions_are_capped(whitelist) -> None:
    wl = whitelist.model_copy(deep=True)
    base = wl.entries[0]
    wl.entries = [
        base.model_copy(update={"app_name": f"Test Lender {c}", "package_id": f"pk.t.{c}"})
        for c in "abcde"
    ]
    match = lookup_by_name(wl, "Test Lendr")
    assert match.status == WhitelistStatus.POSSIBLE_MATCH
    assert len(match.suggestions) == config.MAX_SUGGESTIONS


# --------------------------------------------------------------------------- impersonation


def test_similar_label_is_found(whitelist) -> None:
    similar = find_similar_app(whitelist, "Test Lendr")  # TC-33 input
    assert similar is not None and similar.app_name == "Test Lender"


def test_similar_label_matches_alias(whitelist) -> None:
    similar = find_similar_app(whitelist, "ڈیمو کیش")
    assert similar is not None and similar.app_name == "Demo Cash"


@pytest.mark.parametrize("label", [None, "", "   ", "Quick Paisa Now", "Tst Lendr"])
def test_dissimilar_label_is_not_flagged(whitelist, label: str | None) -> None:
    assert find_similar_app(whitelist, label) is None

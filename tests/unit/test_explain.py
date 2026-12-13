"""Bilingual verdict and lookup texts (SPEC §6.8)."""

from __future__ import annotations

import pytest

from qarzxray.explain import REASON_LEVEL, all_texts, status_text, verdict_text
from qarzxray.models import Level, Reason, WhitelistEntry, WhitelistStatus

ENTRY = WhitelistEntry(
    nbfc="Test Lender Ltd", app_name="Test Lender", category="nano", package_id="pk.test.lender"
)


def test_reason_levels_match_decision_table() -> None:
    assert REASON_LEVEL == {
        Reason.NOT_OFFICIAL_BUILD: Level.RED,
        Reason.IMPERSONATION: Level.RED,
        Reason.NOT_LISTED: Level.RED,
        Reason.LISTED_RISKY: Level.ORANGE,
        Reason.LISTED_CLEAN: Level.GREEN,
    }


def test_copy_deck_titles() -> None:
    assert verdict_text(Level.RED, Reason.NOT_LISTED)["title_en"] == (
        "Not found on SECP's approved list"
    )
    assert verdict_text(Level.GREEN, Reason.LISTED_CLEAN)["title_ur"] == (
        "منظور شدہ ہے، اور اس کی اجازتیں عام لگتی ہیں"
    )
    risky = verdict_text(Level.ORANGE, Reason.LISTED_RISKY)
    assert risky["title_en"] == "Approved, but asks for access SECP restricts"


def test_impersonation_names_the_approved_app() -> None:
    text = verdict_text(Level.RED, Reason.IMPERSONATION, similar_name="Test Lender")
    assert text["title_en"] == "Looks like Test Lender, but it is not the official app"
    assert text["title_ur"] == "یہ Test Lender جیسی لگتی ہے، مگر یہ اصل ایپ نہیں ہے"
    assert "Test Lender" in text["summary_en"] and "Test Lender" in text["summary_ur"]


def test_not_official_build_names_the_listed_app() -> None:
    text = verdict_text(Level.RED, Reason.NOT_OFFICIAL_BUILD, app_name="Demo Cash")
    assert text["title_en"] == "Uses Demo Cash's name, but is not the official version"
    assert "{app}" not in text["summary_en"] + text["summary_ur"]


@pytest.mark.parametrize("reason", [Reason.IMPERSONATION, Reason.NOT_OFFICIAL_BUILD])
@pytest.mark.parametrize("name", [None, "", "   "])
def test_missing_name_uses_generic_text(reason: Reason, name: str | None) -> None:
    text = verdict_text(Level.RED, reason, app_name=name, similar_name=name)
    joined = " ".join([text["title_en"], text["title_ur"], text["summary_en"], text["summary_ur"]])
    assert "{app}" not in joined
    assert "approved app" in text["title_en"]


def test_names_with_braces_are_inserted_literally() -> None:
    text = verdict_text(Level.RED, Reason.IMPERSONATION, similar_name="Odd {nbfc} Name")
    assert text["title_en"].startswith("Looks like Odd {nbfc} Name,")


def test_risky_without_secp_restricted_access_does_not_cite_secp() -> None:
    text = verdict_text(Level.ORANGE, Reason.LISTED_RISKY, secp_restricted=False)
    assert "SECP" not in text["title_en"] and "SECP" not in text["title_ur"]
    assert text["title_en"] == "Approved, but asks for sensitive access"


def test_level_must_agree_with_reason() -> None:
    with pytest.raises(ValueError, match="always has level"):
        verdict_text(Level.GREEN, Reason.NOT_LISTED)


def test_accepts_plain_strings() -> None:
    assert verdict_text("RED", "NOT_LISTED")["advice_en"][0] == "Don't install this app."


@pytest.mark.parametrize("reason", list(Reason))
def test_every_reason_has_matching_advice_lists(reason: Reason) -> None:
    text = verdict_text(REASON_LEVEL[reason], reason, app_name="A", similar_name="B")
    assert text["advice_en"]
    assert len(text["advice_en"]) == len(text["advice_ur"])


def test_red_verdicts_start_with_dont_install() -> None:
    for reason, level in REASON_LEVEL.items():
        advice = verdict_text(level, reason)["advice_en"]
        assert (advice[0] == "Don't install this app.") == (level == Level.RED)


def test_status_text_listed_names_app_and_nbfc() -> None:
    text = status_text(WhitelistStatus.LISTED, ENTRY)
    assert text["status_text_en"] == "Found on SECP's approved list: Test Lender (Test Lender Ltd)."
    assert "Test Lender Ltd" in text["status_text_ur"]


def test_status_text_other_statuses() -> None:
    assert status_text(WhitelistStatus.LISTED)["status_text_en"] == "Found on SECP's approved list."
    assert "Did you mean" in status_text("POSSIBLE_MATCH")["status_text_en"]
    not_listed = status_text(WhitelistStatus.NOT_LISTED, ENTRY)
    assert not_listed["status_text_en"] == "Not found on SECP's approved list."


def test_all_texts_has_no_placeholders_left_unexpected() -> None:
    for text in all_texts():
        assert text.strip()
        for token in ("{", "}"):
            if token in text:
                assert "{app}" in text or "{nbfc}" in text

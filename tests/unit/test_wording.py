"""Wording and bilingual completeness across server-side texts.

TC-38: no user-facing string contains a forbidden word (SPEC §3.3).
TC-39: every finding, capability, verdict and status text has non-empty EN and UR text.
Phase 3 adds the web interface strings (web/i18n/en.json and ur.json).
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from qarzxray import config, explain
from qarzxray.explain import REASON_LEVEL, status_text, verdict_text
from qarzxray.models import WhitelistEntry, WhitelistStatus

URDU = re.compile(r"[؀-ۿ]")
EXPLAIN_SOURCE = Path(explain.__file__)


def _strings(node: Any) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)


def _explain_literals() -> list[str]:
    tree = ast.parse(EXPLAIN_SOURCE.read_text(encoding="utf-8"))
    return [
        n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


def _generated_texts() -> list[str]:
    entry = WhitelistEntry(nbfc="N", app_name="A", category="nano")
    texts: list[str] = []
    for reason, level in REASON_LEVEL.items():
        for kwargs in ({}, {"app_name": "A", "similar_name": "B"}, {"secp_restricted": False}):
            texts.extend(_strings(verdict_text(level, reason, **kwargs)))
    for status in WhitelistStatus:
        texts.extend(status_text(status, entry).values())
        texts.extend(status_text(status).values())
    return texts


def _forbidden_in(text: str) -> list[str]:
    lowered = text.casefold()
    return [word for word in config.FORBIDDEN_WORDS if word.casefold() in lowered]


# --------------------------------------------------------------------------- TC-38


def test_tc38_rules_yaml_has_no_forbidden_words() -> None:
    data = yaml.safe_load(config.RULES_PATH.read_text(encoding="utf-8"))
    hits = {text: _forbidden_in(text) for text in _strings(data) if _forbidden_in(text)}
    assert hits == {}


def test_tc38_explain_module_has_no_forbidden_words() -> None:
    hits = {
        t: _forbidden_in(t) for t in _explain_literals() + _generated_texts() if _forbidden_in(t)
    }
    assert hits == {}


@pytest.mark.parametrize("word", config.FORBIDDEN_WORDS)
def test_tc38_detector_catches_each_word(word: str) -> None:
    assert _forbidden_in(f"x {word.upper()} y") == [word]


# --------------------------------------------------------------------------- TC-39


def _assert_pair(en: str, ur: str, where: str) -> None:
    assert en.strip(), f"{where}: empty English"
    assert ur.strip(), f"{where}: empty Urdu"
    assert URDU.search(ur), f"{where}: Urdu text has no Urdu letters"
    assert not URDU.search(en), f"{where}: English text contains Urdu letters"


def test_tc39_findings_and_capabilities_are_bilingual(rules) -> None:
    for item in [*rules.permissions, *rules.capabilities]:
        _assert_pair(item.title_en, item.title_ur, f"{item.id}.title")
        _assert_pair(item.why_en, item.why_ur, f"{item.id}.why")


@pytest.mark.parametrize("reason", list(REASON_LEVEL))
@pytest.mark.parametrize("kwargs", [{}, {"app_name": "A", "similar_name": "B"}])
def test_tc39_verdicts_are_bilingual(reason, kwargs) -> None:
    text = verdict_text(REASON_LEVEL[reason], reason, **kwargs)
    _assert_pair(text["title_en"], text["title_ur"], f"{reason}.title")
    _assert_pair(text["summary_en"], text["summary_ur"], f"{reason}.summary")
    for en, ur in zip(text["advice_en"], text["advice_ur"], strict=True):
        _assert_pair(en, ur, f"{reason}.advice")


@pytest.mark.parametrize("status", list(WhitelistStatus))
def test_tc39_status_texts_are_bilingual(status) -> None:
    text = status_text(status)
    _assert_pair(text["status_text_en"], text["status_text_ur"], str(status))


# --------------------------------------------------------------------------- API errors + CLI


def test_tc38_api_errors_and_cli_texts_have_no_forbidden_words() -> None:
    from api import errors
    from qarzxray import cli

    texts = errors.all_texts() + cli.all_texts()
    assert {t: _forbidden_in(t) for t in texts if _forbidden_in(t)} == {}


def test_tc39_every_api_error_is_bilingual() -> None:
    from api.errors import ERRORS

    for code, info in ERRORS.items():
        _assert_pair(info.message_en, info.message_ur, f"error.{code}")


def test_tc39_every_cli_text_is_bilingual() -> None:
    from qarzxray.cli import TEXTS

    for key, (en, ur) in TEXTS.items():
        _assert_pair(en, ur, f"cli.{key}")


# --------------------------------------------------------------------------- web i18n (Phase 3)

WEB_I18N = config.WEB_DIR / "i18n"
# Keys whose value is not in the file's own language on purpose: the toggle names the
# *other* language, and the score is digits only.
NOT_IN_OWN_LANGUAGE = {"lang.switch", "report.score"}
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _web_strings(lang: str) -> dict[str, str]:
    return json.loads((WEB_I18N / f"{lang}.json").read_text(encoding="utf-8"))


def _shown(table: dict[str, str]) -> dict[str, str]:
    """Keys starting with "_" are notes for translators, never displayed."""
    return {k: v for k, v in table.items() if not k.startswith("_")}


@pytest.mark.parametrize("lang", ["en", "ur"])
def test_tc38_web_i18n_has_no_forbidden_words(lang: str) -> None:
    table = _web_strings(lang)
    assert {k: _forbidden_in(v) for k, v in table.items() if _forbidden_in(v)} == {}


def test_tc39_web_i18n_files_have_identical_keys() -> None:
    en, ur = _web_strings("en"), _web_strings("ur")
    assert sorted(en) == sorted(ur)
    assert list(en) == list(ur), "keep both files in the same order for review"


def test_tc39_web_i18n_every_key_is_bilingual() -> None:
    en, ur = _shown(_web_strings("en")), _shown(_web_strings("ur"))
    for key in en:
        if key in NOT_IN_OWN_LANGUAGE:
            assert en[key].strip() and ur[key].strip(), key
            continue
        _assert_pair(en[key], ur[key], f"web.{key}")


def test_tc39_web_i18n_placeholders_match() -> None:
    en, ur = _web_strings("en"), _web_strings("ur")
    for key in _shown(en):
        assert set(PLACEHOLDER.findall(en[key])) == set(PLACEHOLDER.findall(ur[key])), key


def test_tc39_web_i18n_copy_deck_keys_match_spec() -> None:
    """Interface keys from the SPEC §6.8 copy deck keep their English wording."""
    en = _web_strings("en")
    assert en["home.tagline"] == "Check a loan app before it checks you."
    assert en["trust.source"] == "Official SECP list · as of {date}"
    assert en["error.offline"] == "Can't reach the checker. Please try again."
    assert en["action.share"] == "Share on WhatsApp"

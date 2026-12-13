"""E2E smoke tests in a real browser (TEST_PLAN §5.6): TC-46, TC-47, TC-48, TC-51, TC-52.

The server runs with the fictional whitelist (Test Lender, Demo Cash, Sample Pay; list
date 1 Jan 2026). Marked e2e: skipped by default, run with `pytest -m e2e`.
"""

from __future__ import annotations

import json
import re

import pytest

from qarzxray import config

pytestmark = pytest.mark.e2e

SAMPLE_RED = json.loads((config.WEB_DIR / "samples" / "sample-red.json").read_text("utf-8"))
# Latin words that may appear in the Urdu interface: acronyms, the toggle naming English,
# the example link, and the list date's digits are not words.
LATIN_ALLOWED_IN_URDU = {"SECP", "APK", "MB", "English", "play", "google", "com", "OTP", "SMS"}


def _check(page, query: str) -> None:
    page.fill("#query", query)
    page.click("form.lookup-form button[type=submit]")


def test_tc46_approved_name_shows_listed_card_with_list_date(app_page) -> None:
    page, problems = app_page
    _check(page, "Test Lender")
    card = page.wait_for_selector(".status-card--LISTED")
    assert page.inner_text(".status-card h1") == "On SECP's approved list"
    text = card.inner_text()
    assert "Test Lender Ltd" in text
    assert "Official SECP list · as of 1 Jan 2026" in text
    assert page.evaluate("location.hash") == "#/result"
    assert page.evaluate("document.activeElement.tagName") == "H1"
    assert problems.console_errors == [] and problems.page_errors == []


def test_tc46_close_name_offers_suggestion_chips(app_page) -> None:
    page, problems = app_page
    _check(page, "Tst Lendr")
    page.wait_for_selector(".status-card--POSSIBLE_MATCH")
    page.click(".chip >> text=Test Lender")
    page.wait_for_selector(".status-card--LISTED")
    page.go_back()
    page.wait_for_selector("#query")
    assert problems.console_errors == []


def test_tc47_sample_report_renders_with_badge(app_page) -> None:
    page, problems = app_page
    page.click(".sample-link")
    page.wait_for_selector(".verdict--RED")
    assert page.inner_text(".sample-badge") == "Sample report — not a real app"
    assert page.inner_text("#verdict-title") == "Not found on SECP's approved list"
    assert page.locator(".items").first.locator("li").count() >= 1
    page.locator(".sample-switch .chip").first.click()
    page.wait_for_selector(".verdict--ORANGE")
    assert problems.console_errors == [] and problems.page_errors == []


def test_tc47_sample_works_offline(browser, live_server) -> None:
    """The service worker caches the app shell and samples; no network needed afterwards."""
    context = browser.new_context(viewport={"width": 360, "height": 800})
    page = context.new_page()
    page.goto(f"{live_server}/#/")
    page.wait_for_selector("html[data-ready]")
    page.evaluate("navigator.serviceWorker.ready.then(() => true)")
    page.reload()
    page.wait_for_function("navigator.serviceWorker.controller !== null")
    context.set_offline(True)
    page.reload()
    page.wait_for_selector("html[data-ready]")
    page.click(".sample-link")
    page.wait_for_selector(".verdict--RED")
    assert page.is_visible(".sample-badge")
    context.close()


def test_tc48_urdu_switch_is_rtl_nastaliq_and_persists(app_page) -> None:
    page, problems = app_page
    page.click("#lang-toggle")
    page.wait_for_selector("html[lang=ur][dir=rtl]")
    body_font = page.evaluate("getComputedStyle(document.body).fontFamily")
    assert body_font.startswith('"Noto Nastaliq Urdu"')
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.fonts.check('18px \"Noto Nastaliq Urdu\"', 'قرض')")

    latin = set(re.findall(r"[A-Za-z]{2,}", page.inner_text("body")))
    assert latin - LATIN_ALLOWED_IN_URDU == set()

    page.reload()
    page.wait_for_selector("html[data-ready]")
    assert page.evaluate("[document.documentElement.lang, document.documentElement.dir]") == [
        "ur",
        "rtl",
    ]
    page.click(".sample-link")
    page.wait_for_selector(".verdict")
    assert page.inner_text("#verdict-title") == SAMPLE_RED["verdict"]["title_ur"]
    assert problems.console_errors == []


def test_tc51_unreachable_checker_offers_retry_and_sample(app_page) -> None:
    page, _ = app_page
    page.route("**/api/**", lambda route: route.abort())
    _check(page, "Test Lender")
    page.wait_for_selector(".error-card")
    assert "Can't reach the checker" in page.inner_text(".error-card h1")
    assert page.is_visible("text=Try again")
    page.click(".sample-link")
    page.wait_for_selector(".verdict--RED")


def test_tc52_script_label_is_shown_as_text_and_never_runs(app_page) -> None:
    page, problems = app_page
    label = '<img src=x onerror="window.__xss=1;alert(1)"><script>alert(2)</script>'
    report = json.loads(json.dumps(SAMPLE_RED))
    report["app"]["label"] = label
    report["app"]["package"] = "pk.<b>bold</b>"
    page.route(
        "**/api/scan",
        lambda route: route.fulfill(status=200, json=report),
    )
    page.set_input_files(
        "#apk-home",
        files=[{"name": "<img src=x onerror=alert(3)>.apk", "mimeType": "x", "buffer": b"PK"}],
    )
    page.wait_for_selector(".verdict")
    page.wait_for_timeout(300)
    assert label in page.inner_text(".verdict__app")
    assert page.evaluate("window.__xss") is None
    assert page.locator("#view img, #view script, #view b").count() == 0
    assert problems.dialogs == []
    assert problems.page_errors == []


def test_real_apk_upload_end_to_end(app_page, real_apk) -> None:
    """Browser upload → streaming guard → real androguard parse → report, no mocks."""
    page, problems = app_page
    page.set_input_files("#apk-home", str(real_apk("demo_red")))
    page.wait_for_selector(".progress")
    page.wait_for_selector(".verdict--RED", timeout=30_000)
    assert "FastQarz Demo" in page.inner_text(".verdict__app")
    assert page.inner_text("#verdict-title") == "Not found on SECP's approved list"
    page.click(".tech summary")
    assert "pk.fastqarz.demo" in page.inner_text(".tech")
    assert problems.console_errors == [] and problems.page_errors == []

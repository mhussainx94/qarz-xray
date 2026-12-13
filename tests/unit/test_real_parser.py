"""The REAL androguard parser on minimal APKs built from committed binary manifests.

TC-11 (automated part): AppInfo fields from a real manifest. TC-20: parsing is fast.
The decision-table rows that need no signature are covered end to end without mocks:
NOT_LISTED (rows 4), IMPERSONATION (row 3) and NOT_OFFICIAL_BUILD for an unsigned
build of a listed package (row 2). Signed APKs (rows 1, 5, 6) stay covered by mocked tests.
"""

from __future__ import annotations

import hashlib
import time

import pytest

from qarzxray import apk_parser, scanner
from qarzxray.models import Level, Reason

RED_PERMISSIONS = {
    "android.permission.CALL_PHONE",
    "android.permission.INTERNET",
    "android.permission.READ_CONTACTS",
    "android.permission.READ_EXTERNAL_STORAGE",
    "android.permission.READ_SMS",
    "android.permission.SEND_SMS",
}


def test_tc11_real_manifest_fields(real_apk) -> None:
    path = real_apk("demo_red")
    app = apk_parser.parse_apk(path)
    assert app.package == "pk.fastqarz.demo"
    assert app.label == "FastQarz Demo"
    assert app.version_name == "1.2"
    assert app.version_code == 1
    assert (app.min_sdk, app.target_sdk) == (24, 34)
    assert set(app.permissions) == RED_PERMISSIONS
    assert app.signed is False
    assert app.cert_sha256 == []
    assert app.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_tc11_clean_manifest_fields(real_apk) -> None:
    app = apk_parser.parse_apk(real_apk("demo_clean_unlisted"))
    assert (app.package, app.label) == ("pk.easycash.demo", "EasyCash Demo")
    assert set(app.permissions) == {
        "android.permission.ACCESS_COARSE_LOCATION",
        "android.permission.CAMERA",
        "android.permission.INTERNET",
    }


def test_tc20_real_parse_is_fast(real_apk) -> None:
    path = real_apk("demo_red")
    started = time.perf_counter()
    apk_parser.parse_apk(path)
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize(
    ("manifest", "changes", "reason", "min_score"),
    [
        ("demo_red", {}, Reason.NOT_LISTED, 70),
        ("demo_clean_unlisted", {}, Reason.NOT_LISTED, 70),
        ("demo_clean_unlisted", {"label": "Test Lendr"}, Reason.IMPERSONATION, 85),
        ("demo_red", {"package": "pk.test.lender"}, Reason.NOT_OFFICIAL_BUILD, 85),
        ("demo_red", {"package": "pk.demo.cash"}, Reason.NOT_OFFICIAL_BUILD, 85),
    ],
)
def test_real_scan_verdicts(fake_whitelist, real_apk, manifest, changes, reason, min_score):
    report = scanner.scan_apk(real_apk(manifest, **changes))
    assert report.verdict.level == Level.RED
    assert report.verdict.reason == reason
    assert report.verdict.score >= min_score
    if reason == Reason.IMPERSONATION:
        assert report.whitelist.similar_to.app_name == "Test Lender"


def test_tc52_script_label_from_a_real_manifest_stays_data(fake_whitelist, real_apk) -> None:
    label = "<b>x</b>"
    report = scanner.scan_apk(real_apk("demo_red", label=label))
    assert report.app.label == label
    assert label not in report.verdict.title_en + report.verdict.summary_en


def test_patch_helper_rejects_longer_strings(real_apk) -> None:
    with pytest.raises(ValueError, match="longer"):
        real_apk("demo_red", label="A label that is far too long")

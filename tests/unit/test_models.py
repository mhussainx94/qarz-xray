"""Domain model validation (SPEC §3.4)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from qarzxray import config
from qarzxray.models import (
    AppInfo,
    Level,
    LookupReport,
    QueryType,
    Reason,
    ReportMeta,
    ScanReport,
    Verdict,
    Whitelist,
    WhitelistEntry,
    WhitelistMatch,
    WhitelistStatus,
    normalize_sha256,
)

HEX = "ab" * 32


def _entry(**overrides) -> dict:
    data = {
        "nbfc": "Test Lender Ltd",
        "app_name": "Test Lender",
        "category": "nano",
        "package_id": "pk.test.lender",
    }
    data.update(overrides)
    return data


def test_normalize_sha256_accepts_colons_and_lowercase() -> None:
    with_colons = ":".join(HEX[i : i + 2] for i in range(0, 64, 2))
    assert normalize_sha256(with_colons) == HEX.upper()


@pytest.mark.parametrize("bad", ["", "XYZ", "AB" * 31, "G" * 64])
def test_normalize_sha256_rejects_bad_values(bad: str) -> None:
    with pytest.raises(ValueError):
        normalize_sha256(bad)


def test_appinfo_normalises_certificates() -> None:
    app = AppInfo(package="pk.x", sha256="0" * 64, signed=True, cert_sha256=[HEX])
    assert app.cert_sha256 == [HEX.upper()]


def test_appinfo_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        AppInfo(package="pk.x", sha256="0", signed=True, unexpected=1)


def test_whitelist_entry_category_is_restricted() -> None:
    with pytest.raises(ValidationError):
        WhitelistEntry(**_entry(category="payday"))


def test_whitelist_entry_cert_none_or_list() -> None:
    assert WhitelistEntry(**_entry()).signing_cert_sha256 is None
    entry = WhitelistEntry(**_entry(signing_cert_sha256=[HEX]))
    assert entry.signing_cert_sha256 == [HEX.upper()]
    with pytest.raises(ValidationError):
        WhitelistEntry(**_entry(signing_cert_sha256=["nope"]))


def test_whitelist_rejects_duplicate_packages() -> None:
    meta = {"source": "s", "source_url": "u", "as_of": "2026-01-01"}
    with pytest.raises(ValidationError, match="duplicate package_id"):
        Whitelist(
            meta=meta, entries=[_entry(), _entry(app_name="Other", package_id="PK.TEST.LENDER")]
        )


def test_whitelist_allows_entries_without_package() -> None:
    meta = {"source": "s", "source_url": "u", "as_of": "2026-01-01", "retrieved_on": None}
    wl = Whitelist(meta=meta, entries=[_entry(package_id=None), _entry(package_id=None)])
    assert wl.meta.as_of == date(2026, 1, 1)
    assert len(wl.entries) == 2


def test_verdict_score_bounds() -> None:
    texts = {
        "title_en": "t",
        "title_ur": "t",
        "summary_en": "s",
        "summary_ur": "s",
        "advice_en": [],
        "advice_ur": [],
    }
    with pytest.raises(ValidationError):
        Verdict(level=Level.RED, reason=Reason.NOT_LISTED, score=101, **texts)


def _meta() -> ReportMeta:
    return ReportMeta(
        engine_version="1.0.0",
        rules_version="r",
        whitelist_as_of=date(2026, 1, 1),
        duration_ms=5,
        generated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_reports_carry_schema_version_and_kind() -> None:
    match = WhitelistMatch(status=WhitelistStatus.NOT_LISTED)
    lookup = LookupReport(
        query="x",
        query_type=QueryType.NAME,
        whitelist=match,
        status_text_en="e",
        status_text_ur="u",
        meta=_meta(),
    )
    assert lookup.schema_version == config.REPORT_SCHEMA_VERSION
    assert lookup.kind == "lookup"

    verdict = Verdict(
        level=Level.RED,
        reason=Reason.NOT_LISTED,
        score=70,
        title_en="t",
        title_ur="t",
        summary_en="s",
        summary_ur="s",
        advice_en=["a"],
        advice_ur=["a"],
    )
    scan = ScanReport(
        app=AppInfo(package="pk.x", sha256="0" * 64, signed=False),
        whitelist=match,
        findings=[],
        capabilities=[],
        other_permissions=[],
        verdict=verdict,
        meta=_meta(),
    )
    dumped = scan.model_dump(mode="json")
    assert dumped["kind"] == "apk_scan"
    assert dumped["verdict"]["level"] == "RED"
    assert dumped["meta"]["whitelist_as_of"] == "2026-01-01"
    assert ScanReport.model_validate(dumped) == scan

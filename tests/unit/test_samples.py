"""web/samples/*.json — sample reports for "Try a sample" (SPEC §6.3, F-10, TC-47 data)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from qarzxray import config
from qarzxray.models import ScanReport
from qarzxray.whitelist import load_whitelist

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = config.WEB_DIR / "samples"
SCRIPT = ROOT / "scripts" / "make_samples.py"

_spec = importlib.util.spec_from_file_location("make_samples", SCRIPT)
make_samples = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_samples)

LEVELS = {"red": "RED", "orange": "ORANGE", "green": "GREEN"}


def _load(name: str) -> dict:
    return json.loads((SAMPLES / f"sample-{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", list(LEVELS))
def test_sample_is_a_valid_scan_report_of_its_level(name: str) -> None:
    report = ScanReport.model_validate(_load(name))
    assert report.verdict.level == LEVELS[name]


@pytest.mark.parametrize("name", list(LEVELS))
def test_sample_uses_no_real_app_or_package(name: str) -> None:
    report = ScanReport.model_validate(_load(name))
    real = load_whitelist(config.WHITELIST_PATH)
    real_packages = {e.package_id for e in real.entries if e.package_id}
    real_names = {e.app_name.casefold() for e in real.entries}
    assert report.app.package not in real_packages
    assert (report.app.label or "").casefold() not in real_names


@pytest.mark.parametrize("name", list(LEVELS))
def test_sample_shows_the_real_list_date(name: str) -> None:
    real = load_whitelist(config.WHITELIST_PATH)
    assert _load(name)["meta"]["whitelist_as_of"] == real.meta.as_of.isoformat()


def test_committed_samples_match_the_generator() -> None:
    """Fails when rules or texts changed without re-running scripts/make_samples.py."""
    fresh = make_samples.build_samples()
    for name in LEVELS:
        assert fresh[name] == _load(name), f"run: python scripts/make_samples.py ({name})"

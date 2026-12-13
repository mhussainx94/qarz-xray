"""Generate web/samples/sample-{red,orange,green}.json (docs/SPEC.md §6.3, F-10).

Usage:
    python scripts/make_samples.py

Each sample is a real ScanReport produced by qarzxray.scanner.scan_app on a hand-made
AppInfo, matched against a small whitelist of clearly fictional lenders (never the real
SECP list, CLAUDE.md rule 6). The fictional list borrows the real list's source and
"as of" date so the sample shows the same date as the live checker; the web client adds a
"Sample report — not a real app" badge. Run again after changing rules or explain texts.
"""

from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from qarzxray import config, scanner
from qarzxray.models import AppInfo, Whitelist, WhitelistEntry
from qarzxray.whitelist import load_whitelist

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "samples"
GENERATED_AT = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)  # fixed so the files are stable

FICTIONAL_ENTRIES = [
    WhitelistEntry(
        nbfc="Demo Finance (Pvt) Ltd",
        app_name="Demo Cash",
        aliases=["ڈیمو کیش"],
        category="nano",
        play_store_url="https://play.google.com/store/apps/details?id=pk.demo.cash",
        package_id="pk.demo.cash",
    ),
    WhitelistEntry(
        nbfc="Sample Credit Ltd",
        app_name="Sample Pay",
        category="other",
        play_store_url="https://play.google.com/store/apps/details?id=pk.sample.pay",
        package_id="pk.sample.pay",
    ),
]

_CERT = "44E72B2EE6B0C620FE3A6010F742E74EB46F308C9989970612289922BEE78996"

SAMPLES: dict[str, AppInfo] = {
    "red": AppInfo(
        package="pk.fastqarz.demo",
        label="FastQarz Demo",
        version_name="1.2",
        version_code=12,
        min_sdk=24,
        target_sdk=34,
        permissions=[
            "android.permission.INTERNET",
            "android.permission.READ_CONTACTS",
            "android.permission.SEND_SMS",
            "android.permission.READ_SMS",
            "android.permission.READ_EXTERNAL_STORAGE",
            "android.permission.CALL_PHONE",
            "android.permission.ACCESS_NETWORK_STATE",
        ],
        sha256="d9240c405ddce1a39f30388a87a47f2621c6f384697871de571a580513360a90",
        signed=True,
        cert_sha256=[_CERT],
    ),
    "orange": AppInfo(
        package="pk.demo.cash",
        label="Demo Cash",
        version_name="3.4.1",
        version_code=341,
        min_sdk=23,
        target_sdk=34,
        permissions=[
            "android.permission.INTERNET",
            "android.permission.READ_CONTACTS",
            "android.permission.CAMERA",
            "android.permission.ACCESS_FINE_LOCATION",
        ],
        sha256="3b7f1c9a0e5d2f4b6a8c0e1d3f5b7a9c2e4f6a8b0c1d3e5f7a9b2c4d6e8f0a1b",
        signed=True,
        cert_sha256=["A1B2C3D4E5F60718293A4B5C6D7E8F90A1B2C3D4E5F60718293A4B5C6D7E8F90"],
    ),
    "green": AppInfo(
        package="pk.sample.pay",
        label="Sample Pay",
        version_name="2.0",
        version_code=20,
        min_sdk=26,
        target_sdk=35,
        permissions=[
            "android.permission.INTERNET",
            "android.permission.CAMERA",
            "android.permission.ACCESS_COARSE_LOCATION",
        ],
        sha256="7e2a9c4b1d6f3a8e0c5b2d7f4a9e1c6b3d8f0a5c2e7b4d9f1a6c3e8b0d5f2a7c",
        signed=True,
        cert_sha256=["0F1E2D3C4B5A69788796A5B4C3D2E1F00F1E2D3C4B5A69788796A5B4C3D2E1F0"],
    ),
}

EXPECTED_LEVEL = {"red": "RED", "orange": "ORANGE", "green": "GREEN"}


def fictional_whitelist() -> Whitelist:
    """The real list's meta (source + date) with fictional entries only."""
    real = load_whitelist(config.WHITELIST_PATH)
    return Whitelist(meta=real.meta, entries=FICTIONAL_ENTRIES)


def build_samples() -> dict[str, dict]:
    """Return {name: report dict} for every sample, scanned against the fictional list."""
    original = config.WHITELIST_PATH
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "fictional_whitelist.json"
        path.write_text(fictional_whitelist().model_dump_json(), encoding="utf-8")
        config.WHITELIST_PATH = path
        scanner.clear_cache()
        try:
            reports = {}
            for name, app in SAMPLES.items():
                report = scanner.scan_app(app)
                report.meta.duration_ms = 0
                report.meta.generated_at = GENERATED_AT
                if report.verdict.level != EXPECTED_LEVEL[name]:
                    raise SystemExit(f"sample {name} came out {report.verdict.level}")
                reports[name] = report.model_dump(mode="json")
            return reports
        finally:
            config.WHITELIST_PATH = original
            scanner.clear_cache()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in build_samples().items():
        target = OUT / f"sample-{name}.json"
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        target.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

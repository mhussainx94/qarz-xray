"""Shared pytest helpers (docs/TEST_PLAN.md §4)."""

from __future__ import annotations

import json
import struct
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"

# Declared (not real) uncompressed size patched into bomb.apk's central directory: ~2 GB.
BOMB_DECLARED_SIZE = 0x7FFF_FFFF


@pytest.fixture
def fixtures_dir() -> Path:
    """Folder holding the fictional test data from TEST_PLAN §4.1."""
    return FIXTURES_DIR


@pytest.fixture
def load_fixture():
    """Load a JSON fixture by file name, e.g. load_fixture("perms_clean.json")."""

    def _load(name: str) -> Any:
        return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))

    return _load


# --------------------------------------------------------------------------- generated files
# TEST_PLAN §4.2: small invalid "APKs" generated in tmp_path, never committed.


def make_not_apk(folder: Path) -> Path:
    path = folder / "not_apk.apk"
    path.write_text("this is a text file, not an APK\n", encoding="utf-8")
    return path


def make_empty(folder: Path) -> Path:
    path = folder / "empty.apk"
    path.write_bytes(b"")
    return path


def make_no_manifest(folder: Path) -> Path:
    path = folder / "no_manifest.apk"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("classes.dex", b"dex\n035\x00")
        archive.writestr("res/values/strings.xml", "<resources/>")
    return path


def make_with_manifest(folder: Path, name: str = "minimal.apk") -> Path:
    """A ZIP that passes the archive checks; its manifest is not valid binary XML."""
    path = folder / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("AndroidManifest.xml", b"\x03\x00\x08\x00not really axml")
        archive.writestr("classes.dex", b"dex\n035\x00")
    return path


def make_many_entries(folder: Path, count: int = 20_001) -> Path:
    path = folder / "many_entries.apk"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("AndroidManifest.xml", b"x")
        for i in range(count - 1):
            archive.writestr(f"f/{i}", b"")
    return path


def make_bomb(folder: Path) -> Path:
    """A tiny ZIP whose central directory declares > 1 GB of uncompressed data."""
    path = folder / "bomb.apk"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("AndroidManifest.xml", b"x")
        archive.writestr("assets/zeros.bin", b"\x00" * 1024)
    data = bytearray(path.read_bytes())
    offset = data.rfind(b"PK\x01\x02")  # central directory header of the last entry
    struct.pack_into("<I", data, offset + 24, BOMB_DECLARED_SIZE)  # uncompressed size field
    path.write_bytes(bytes(data))
    return path


@pytest.fixture
def bad_apks(tmp_path: Path) -> dict[str, Path]:
    """The generated invalid inputs from TEST_PLAN §4.2, keyed by short name."""
    return {
        "not_apk": make_not_apk(tmp_path),
        "empty": make_empty(tmp_path),
        "no_manifest": make_no_manifest(tmp_path),
        "many_entries": make_many_entries(tmp_path),
        "bomb": make_bomb(tmp_path),
    }


@pytest.fixture
def apk_files() -> SimpleNamespace:
    """The generator functions above, for tests that need one file or custom settings."""
    return SimpleNamespace(
        not_apk=make_not_apk,
        empty=make_empty,
        no_manifest=make_no_manifest,
        with_manifest=make_with_manifest,
        many_entries=make_many_entries,
        bomb=make_bomb,
    )


# --------------------------------------------------------------------------- core data


@pytest.fixture(scope="session")
def whitelist():
    """The fictional whitelist from tests/fixtures/whitelist_fake.json (TEST_PLAN §4.1)."""
    from qarzxray.whitelist import load_whitelist

    return load_whitelist(FIXTURES_DIR / "whitelist_fake.json")


@pytest.fixture(scope="session")
def rules():
    """The real rules file data/permission_rules.yaml."""
    from qarzxray.rules import load_rules

    return load_rules()


# --------------------------------------------------------------------------- scanner + API


@pytest.fixture
def fake_whitelist(monkeypatch):
    """Point the scanner at the fictional whitelist (and reload its cache around the test)."""
    from qarzxray import config, scanner

    monkeypatch.setattr(config, "WHITELIST_PATH", FIXTURES_DIR / "whitelist_fake.json")
    scanner.clear_cache()
    yield
    scanner.clear_cache()


@pytest.fixture
def mock_manifest(monkeypatch):
    """Mock the androguard layer: read_manifest returns an appinfo_<name>.json fixture.

    Call it with the fixture's short name, e.g. mock_manifest("listed_clean"). The real
    size, magic-byte and archive checks still run; sha256 is computed from the real file.
    """
    from qarzxray import apk_parser

    def _use(name: str) -> dict[str, Any]:
        fields = json.loads((FIXTURES_DIR / f"appinfo_{name}.json").read_text(encoding="utf-8"))
        fields.pop("sha256")
        monkeypatch.setattr(apk_parser, "read_manifest", lambda path: dict(fields))
        return fields

    return _use


# --------------------------------------------------------------------------- real manifests
# tests/fixtures/axml/*.axml are real binary AndroidManifest.xml files (fictional apps, no
# code) taken from the local demo APKs. Zipping one in tmp_path gives a minimal, unsigned
# APK that goes through the REAL androguard parser — no .apk file is ever committed.

AXML_DIR = FIXTURES_DIR / "axml"


def patch_axml_string(data: bytes, old: str, new: str) -> bytes:
    """Replace one UTF-16 string-pool entry in a binary manifest with a string no longer
    than the original (the pool keeps its size; the unused tail becomes zero padding)."""
    if len(new) > len(old):
        raise ValueError("the new string must not be longer than the old one")
    before = struct.pack("<H", len(old)) + old.encode("utf-16-le") + b"\x00\x00"
    after = struct.pack("<H", len(new)) + new.encode("utf-16-le") + b"\x00\x00"
    after += b"\x00" * (len(before) - len(after))
    if data.count(before) != 1:
        raise ValueError(f"string {old!r} not found exactly once")
    return data.replace(before, after)


def make_real_apk(
    folder: Path, manifest: str, *, label: str | None = None, package: str | None = None
) -> Path:
    """Zip tests/fixtures/axml/<manifest>.axml as an APK, optionally renaming label/package."""
    data = (AXML_DIR / f"{manifest}.axml").read_bytes()
    original = {
        "demo_red": ("FastQarz Demo", "pk.fastqarz.demo"),
        "demo_clean_unlisted": ("EasyCash Demo", "pk.easycash.demo"),
    }[manifest]
    if label is not None:
        data = patch_axml_string(data, original[0], label)
    if package is not None:
        data = patch_axml_string(data, original[1], package)
    path = folder / f"{manifest}.apk"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("AndroidManifest.xml", data)
    return path


@pytest.fixture
def real_apk(tmp_path: Path):
    """Factory: real_apk("demo_red", label=..., package=...) -> path of a parseable APK."""

    def _make(manifest: str, **changes: str) -> Path:
        return make_real_apk(tmp_path, manifest, **changes)

    return _make

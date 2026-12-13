"""APK intake validation and manifest reading (SPEC §4 errors, §7; TEST_PLAN §5.2).

No real APKs: invalid inputs are generated in tmp_path (TEST_PLAN §4.2) and androguard's
APK class is replaced by a stub for the success path.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from qarzxray import apk_parser, config
from qarzxray.apk_parser import (
    ApkError,
    FileTooLargeError,
    NotAnApkError,
    SuspiciousArchiveError,
    UnreadableApkError,
    parse_apk,
)


class FakeCert:
    def __init__(self, der: bytes) -> None:
        self._der = der

    def dump(self) -> bytes:
        return self._der


class BrokenCert:
    def dump(self) -> bytes:
        raise ValueError("bad certificate")


class FakeApk:
    """Stands in for androguard.core.apk.APK; attribute overrides change behaviour."""

    def __init__(self, **overrides) -> None:
        self.values = {
            "is_valid_APK": True,
            "get_package": "pk.test.lender",
            "get_app_name": "Test Lender",
            "get_androidversion_name": "1.2",
            "get_androidversion_code": "12",
            "get_min_sdk_version": "24",
            "get_target_sdk_version": "34",
            "get_permissions": [
                "android.permission.INTERNET",
                "android.permission.READ_CONTACTS",
                "android.permission.INTERNET",
            ],
            "is_signed": True,
            "get_certificates": [FakeCert(b"cert-one"), FakeCert(b"cert-one"), BrokenCert()],
        }
        self.values.update(overrides)

    def __getattr__(self, name: str):
        value = self.values[name]

        def getter():
            if isinstance(value, Exception):
                raise value
            return value

        return getter


@pytest.fixture
def fake_androguard(monkeypatch):
    """Patch the androguard opener; returns a setter for the fake's overrides."""
    state: dict = {}

    def opener(path: Path):
        if "open_error" in state:
            raise state["open_error"]
        return FakeApk(**state.get("overrides", {}))

    monkeypatch.setattr(apk_parser, "_open_apk", opener)

    def configure(open_error: Exception | None = None, **overrides) -> None:
        if open_error is not None:
            state["open_error"] = open_error
        state["overrides"] = overrides

    return configure


# --------------------------------------------------------------------------- error codes


def test_error_codes_match_api_contract() -> None:
    assert NotAnApkError.code == "NOT_AN_APK"
    assert FileTooLargeError.code == "FILE_TOO_LARGE"
    assert SuspiciousArchiveError.code == "SUSPICIOUS_ARCHIVE"
    assert UnreadableApkError.code == "UNREADABLE_APK"
    for cls in (NotAnApkError, FileTooLargeError, SuspiciousArchiveError, UnreadableApkError):
        assert issubclass(cls, ApkError)


@pytest.mark.parametrize(
    ("name", "error"),
    [
        ("not_apk", NotAnApkError),  # TC-12
        ("empty", NotAnApkError),  # TC-13
        ("no_manifest", UnreadableApkError),  # TC-15
        ("many_entries", SuspiciousArchiveError),  # TC-16
        ("bomb", SuspiciousArchiveError),  # TC-17
    ],
)
def test_invalid_inputs_raise_typed_errors(
    tmp_path: Path, apk_files, name: str, error: type[ApkError]
) -> None:
    with pytest.raises(error):
        parse_apk(getattr(apk_files, name)(tmp_path))


def test_missing_file_is_not_an_apk(tmp_path: Path) -> None:
    with pytest.raises(NotAnApkError):
        parse_apk(tmp_path / "missing.apk")


def test_too_large_checked_before_anything_else(tmp_path: Path, apk_files, monkeypatch) -> None:
    path = apk_files.empty(tmp_path)
    path.write_bytes(b"not a zip at all, but larger than the patched limit")
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 10)
    with pytest.raises(FileTooLargeError):
        parse_apk(path)


def test_broken_zip_with_magic_is_unreadable(tmp_path: Path) -> None:
    path = tmp_path / "broken.apk"
    path.write_bytes(config.ZIP_MAGIC + b"\x00" * 64)
    with pytest.raises(UnreadableApkError):
        parse_apk(path)


def test_bomb_is_rejected_without_decompressing(tmp_path: Path, apk_files, monkeypatch) -> None:
    path = apk_files.bomb(tmp_path)

    def no_read(*args, **kwargs):
        raise AssertionError("archive content must not be read")

    monkeypatch.setattr(apk_parser.zipfile.ZipFile, "read", no_read)
    monkeypatch.setattr(apk_parser.zipfile.ZipFile, "open", no_read)
    with pytest.raises(SuspiciousArchiveError):
        parse_apk(path)


def test_real_androguard_failure_is_wrapped(tmp_path: Path, apk_files) -> None:
    """The real androguard on a ZIP with a garbage manifest must not leak its exception."""
    with pytest.raises(UnreadableApkError):
        parse_apk(apk_files.with_manifest(tmp_path))


# --------------------------------------------------------------------------- success path


def test_parse_success_reads_manifest_fields(tmp_path: Path, apk_files, fake_androguard) -> None:
    fake_androguard()
    path = apk_files.with_manifest(tmp_path)
    app = parse_apk(path)

    assert app.package == "pk.test.lender"
    assert app.label == "Test Lender"
    assert app.version_name == "1.2"
    assert app.version_code == 12
    assert app.min_sdk == 24
    assert app.target_sdk == 34
    assert app.permissions == ["android.permission.INTERNET", "android.permission.READ_CONTACTS"]
    assert app.signed is True
    assert app.cert_sha256 == [hashlib.sha256(b"cert-one").hexdigest().upper()]
    assert app.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_parse_tolerates_missing_optional_fields(
    tmp_path: Path, apk_files, fake_androguard
) -> None:
    fake_androguard(
        get_app_name=RuntimeError("no resources"),
        get_androidversion_name=None,
        get_androidversion_code="not-a-number",
        get_min_sdk_version="",
        get_target_sdk_version=None,
        get_permissions=KeyError("x"),
        is_signed=False,
        get_certificates=[],
    )
    app = parse_apk(apk_files.with_manifest(tmp_path))
    assert app.label is None
    assert app.version_name is None
    assert app.version_code is None
    assert app.min_sdk is None
    assert app.target_sdk is None
    assert app.permissions == []
    assert app.signed is False
    assert app.cert_sha256 == []


def test_label_is_kept_verbatim(tmp_path: Path, apk_files, fake_androguard) -> None:
    """Attacker-controlled labels are data: stored as-is, escaped only by the UI (TC-52)."""
    label = "<img src=x onerror=alert(1)>"
    fake_androguard(get_app_name=label)
    assert parse_apk(apk_files.with_manifest(tmp_path)).label == label


@pytest.mark.parametrize(
    "overrides",
    [
        {"is_valid_APK": False},
        {"get_package": ""},
        {"get_package": RuntimeError("boom")},
    ],
)
def test_invalid_manifest_is_unreadable(
    tmp_path: Path, apk_files, fake_androguard, overrides
) -> None:
    fake_androguard(**overrides)
    with pytest.raises(UnreadableApkError):
        parse_apk(apk_files.with_manifest(tmp_path))


def test_open_failure_is_unreadable(tmp_path: Path, apk_files, fake_androguard) -> None:
    fake_androguard(open_error=MemoryError("androguard blew up"))
    with pytest.raises(UnreadableApkError):
        parse_apk(apk_files.with_manifest(tmp_path))


# --------------------------------------------------------------------------- local headers
# androguard reads ZIP entries with apkInspector, which trusts the LARGER of the local-header
# and central-directory sizes. A bomb can declare a tiny size in the central directory and a
# huge one in the local header, so the archive check must read both (SPEC §7 threat review).


def _zip_with(tmp_path: Path, entries: dict[str, bytes]) -> Path:
    import zipfile

    path = tmp_path / "patched.apk"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


def _patch_sizes(path: Path, name: str, size: int, *, local: bool, central: bool) -> None:
    """Overwrite the declared uncompressed size of one entry in its local and/or central header."""
    import struct
    import zipfile

    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo(name)
    data = bytearray(path.read_bytes())
    if local:
        assert data[info.header_offset : info.header_offset + 4] == b"PK\x03\x04"
        struct.pack_into("<I", data, info.header_offset + 22, size)
    if central:
        marker = b"PK\x01\x02"
        offset = data.find(marker)
        while offset != -1:
            name_len = struct.unpack_from("<H", data, offset + 28)[0]
            if data[offset + 46 : offset + 46 + name_len] == name.encode():
                struct.pack_into("<I", data, offset + 24, size)
                break
            offset = data.find(marker, offset + 4)
    path.write_bytes(bytes(data))


def test_local_header_bomb_is_suspicious(tmp_path: Path, monkeypatch) -> None:
    path = _zip_with(tmp_path, {"AndroidManifest.xml": b"x" * 100})
    _patch_sizes(path, "AndroidManifest.xml", 1_500_000_000, local=True, central=False)
    monkeypatch.setattr(apk_parser, "read_manifest", _never_called)
    with pytest.raises(SuspiciousArchiveError):
        apk_parser.parse_apk(path)


def test_oversized_manifest_entry_is_suspicious(tmp_path: Path, monkeypatch) -> None:
    path = _zip_with(tmp_path, {"AndroidManifest.xml": b"x" * 100})
    size = config.MAX_PARSED_ENTRY_BYTES + 1
    _patch_sizes(path, "AndroidManifest.xml", size, local=True, central=True)
    monkeypatch.setattr(apk_parser, "read_manifest", _never_called)
    with pytest.raises(SuspiciousArchiveError):
        apk_parser.parse_apk(path)


@pytest.mark.parametrize("name", ["resources.arsc", "META-INF/CERT.RSA"])
def test_oversized_parsed_entries_are_suspicious(tmp_path: Path, monkeypatch, name) -> None:
    path = _zip_with(tmp_path, {"AndroidManifest.xml": b"x", name: b"y" * 100})
    _patch_sizes(path, name, config.MAX_PARSED_ENTRY_BYTES + 1, local=True, central=True)
    monkeypatch.setattr(apk_parser, "read_manifest", _never_called)
    with pytest.raises(SuspiciousArchiveError):
        apk_parser.parse_apk(path)


def test_large_entries_that_are_never_parsed_are_allowed(tmp_path: Path) -> None:
    """Big assets or dex files are normal; only the declared total limit applies to them."""
    path = _zip_with(tmp_path, {"AndroidManifest.xml": b"x", "assets/big.bin": b"z" * 100})
    big = config.MAX_PARSED_ENTRY_BYTES * 4
    _patch_sizes(path, "assets/big.bin", big, local=True, central=True)
    apk_parser.check_archive(path)  # no exception


def _move_local_header_offset(path: Path, new_offset: int) -> None:
    """Point the (only) central-directory entry at another offset."""
    import struct

    data = bytearray(path.read_bytes())
    central = data.find(b"PK\x01\x02")
    struct.pack_into("<I", data, central + 42, new_offset)
    path.write_bytes(bytes(data))


def test_local_header_that_does_not_match_is_unreadable(tmp_path: Path) -> None:
    path = _zip_with(tmp_path, {"AndroidManifest.xml": b"x" * 100})
    _move_local_header_offset(path, 4)  # inside the real header: no "PK\x03\x04" there
    with pytest.raises(UnreadableApkError):
        apk_parser.check_archive(path)


def test_truncated_local_header_is_unreadable(tmp_path: Path) -> None:
    path = _zip_with(tmp_path, {"AndroidManifest.xml": b"x" * 100})
    _move_local_header_offset(path, path.stat().st_size - 10)
    with pytest.raises(UnreadableApkError):
        apk_parser.check_archive(path)


def _never_called(path):
    raise AssertionError("androguard must not be reached")


def test_manifest_values_the_model_rejects_are_unreadable(tmp_path: Path, monkeypatch) -> None:
    path = _zip_with(tmp_path, {"AndroidManifest.xml": b"x"})
    fields = {"package": "pk.x", "signed": True, "cert_sha256": ["not-a-fingerprint"]}
    monkeypatch.setattr(apk_parser, "read_manifest", lambda p: dict(fields))
    with pytest.raises(UnreadableApkError):
        apk_parser.parse_apk(path)

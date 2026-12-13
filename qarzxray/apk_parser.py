"""Static APK reader (docs/SPEC.md §2.3, §7).

Public API:
    parse_apk(path: Path) -> AppInfo
    ApkError and its subclasses NotAnApkError, FileTooLargeError, SuspiciousArchiveError,
    UnreadableApkError — each has a ``code`` equal to the API error code in SPEC §4.

Steps, in this order:
    1. Reject files larger than config.MAX_UPLOAD_BYTES.
    2. Check the first bytes equal config.ZIP_MAGIC.
    3. Read the ZIP headers only (nothing decompressed): at most config.MAX_ARCHIVE_ENTRIES
       entries and config.MAX_UNCOMPRESSED_BYTES in total. Each entry's size is the larger of
       its central-directory and local-header values, because androguard's ZIP reader
       (apkInspector) inflates up to that larger value. Entries the parser inflates
       (manifest, resources.arsc, META-INF/*) may each declare at most
       config.MAX_PARSED_ENTRY_BYTES.
    4. Parse with androguard's APK class: package, label, version name/code, min/target SDK,
       requested permissions, signing certificates (SHA-256 of each certificate's DER bytes).
    5. Compute the SHA-256 of the whole file.

Errors: raise typed exceptions that map 1:1 to the API error codes in SPEC §4
(NOT_AN_APK, FILE_TOO_LARGE, SUSPICIOUS_ARCHIVE, UNREADABLE_APK). Wrap every androguard
exception — never let one escape.

Never install, execute or decompile app code: androguard's APK class only, never AnalyzeAPK.
androguard 4.x logs heavily through loguru; silence or lower its logging here.
"""

from __future__ import annotations

import hashlib
import struct
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from loguru import logger

from qarzxray import config
from qarzxray.models import AppInfo

# androguard logs every parsing step through loguru; keep it out of our output.
logger.disable("androguard")

MANIFEST_NAME = "AndroidManifest.xml"
_LOCAL_HEADER = struct.Struct("<4s18xI")  # signature, then uncompressed size at offset 22
_LOCAL_MAGIC = b"PK\x03\x04"
_HASH_CHUNK = 1024 * 1024

T = TypeVar("T")


class ApkError(Exception):
    """Base class for every input problem the parser reports. ``code`` is the API code."""

    code = "UNREADABLE_APK"


class NotAnApkError(ApkError):
    code = "NOT_AN_APK"


class FileTooLargeError(ApkError):
    code = "FILE_TOO_LARGE"


class SuspiciousArchiveError(ApkError):
    code = "SUSPICIOUS_ARCHIVE"


class UnreadableApkError(ApkError):
    code = "UNREADABLE_APK"


# --------------------------------------------------------------------------- validation


def check_size(path: Path) -> int:
    """Return the file size; raise if it is empty-or-missing (NOT_AN_APK) or too large."""
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise NotAnApkError("file cannot be read") from exc
    if size > config.MAX_UPLOAD_BYTES:
        raise FileTooLargeError(f"file is larger than {config.MAX_UPLOAD_BYTES} bytes")
    return size


def check_magic(path: Path) -> None:
    """Raise NotAnApkError unless the file starts with the ZIP local-file-header magic."""
    with path.open("rb") as handle:
        head = handle.read(len(config.ZIP_MAGIC))
    if head != config.ZIP_MAGIC:
        raise NotAnApkError("missing ZIP magic bytes")


def _is_parsed_entry(name: str) -> bool:
    """Entries androguard inflates while reading the manifest, label and certificates."""
    return name in (MANIFEST_NAME, "resources.arsc") or name.startswith("META-INF/")


def _declared_sizes(path: Path, infos: list[zipfile.ZipInfo]) -> list[int]:
    """Per entry, the larger of the central-directory and local-header uncompressed size."""
    sizes = []
    with path.open("rb") as handle:
        for info in infos:
            handle.seek(info.header_offset)
            raw = handle.read(_LOCAL_HEADER.size)
            if len(raw) < _LOCAL_HEADER.size:
                raise UnreadableApkError("truncated local header")
            magic, local_size = _LOCAL_HEADER.unpack(raw)
            if magic != _LOCAL_MAGIC:
                raise UnreadableApkError("local header does not match the central directory")
            sizes.append(max(info.file_size, local_size))
    return sizes


def check_archive(path: Path) -> None:
    """Inspect the ZIP headers only (nothing is decompressed).

    Raises SuspiciousArchiveError for too many entries, too much declared uncompressed
    data in total, or a parsed entry (manifest, resources, signatures) declaring more than
    config.MAX_PARSED_ENTRY_BYTES; UnreadableApkError for a broken archive or a missing
    AndroidManifest.xml.
    """
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError) as exc:
        raise UnreadableApkError("broken ZIP archive") from exc

    if len(infos) > config.MAX_ARCHIVE_ENTRIES:
        raise SuspiciousArchiveError(f"archive has more than {config.MAX_ARCHIVE_ENTRIES} entries")
    if sum(info.file_size for info in infos) > config.MAX_UNCOMPRESSED_BYTES:
        raise SuspiciousArchiveError("declared uncompressed size is too large")
    if not any(info.filename == MANIFEST_NAME for info in infos):
        raise UnreadableApkError("no AndroidManifest.xml")
    sizes = _declared_sizes(path, infos)
    if sum(sizes) > config.MAX_UNCOMPRESSED_BYTES:
        raise SuspiciousArchiveError("local headers declare too much uncompressed data")
    for info, size in zip(infos, sizes, strict=True):
        if _is_parsed_entry(info.filename) and size > config.MAX_PARSED_ENTRY_BYTES:
            raise SuspiciousArchiveError(f"{info.filename} declares too much data")


def sha256_file(path: Path) -> str:
    """SHA-256 of the whole file, lowercase hex."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_HASH_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


# --------------------------------------------------------------------------- androguard


def _open_apk(path: Path) -> Any:
    """Open the APK with androguard's APK class (manifest + resources, no code analysis)."""
    from androguard.core.apk import APK  # imported lazily: heavy module

    return APK(str(path))


def _safe(getter: Callable[[], T], default: T) -> T:
    """Call an androguard getter; any exception or empty value yields ``default``."""
    try:
        value = getter()
    except Exception:  # noqa: BLE001 — androguard raises many unrelated types on bad input
        return default
    return default if value in (None, "") else value


def _to_str(value: object) -> str | None:
    return None if value is None else str(value)


def _to_int(value: object) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _cert_fingerprints(apk: Any) -> list[str]:
    """SHA-256 of each signing certificate's DER bytes, uppercase hex, de-duplicated."""
    certs = _safe(apk.get_certificates, [])
    fingerprints: list[str] = []
    for cert in certs:
        try:
            der = cert.dump()
        except Exception:  # noqa: BLE001, S112 — skip a certificate we cannot serialise
            continue
        fingerprint = hashlib.sha256(der).hexdigest().upper()
        if fingerprint not in fingerprints:
            fingerprints.append(fingerprint)
    return fingerprints


def read_manifest(path: Path) -> dict[str, Any]:
    """Read manifest fields with androguard; raise UnreadableApkError on any failure."""
    try:
        apk = _open_apk(path)
        valid = apk.is_valid_APK()
        package = apk.get_package()
    except Exception as exc:  # noqa: BLE001 — wrap every androguard exception
        raise UnreadableApkError("androguard could not parse the file") from exc
    if not valid or not package:
        raise UnreadableApkError("no valid AndroidManifest.xml")

    permissions = _safe(apk.get_permissions, [])
    return {
        "package": str(package),
        "label": _to_str(_safe(apk.get_app_name, None)),
        "version_name": _to_str(_safe(apk.get_androidversion_name, None)),
        "version_code": _to_int(_safe(apk.get_androidversion_code, None)),
        "min_sdk": _to_int(_safe(apk.get_min_sdk_version, None)),
        "target_sdk": _to_int(_safe(apk.get_target_sdk_version, None)),
        "permissions": sorted({str(p) for p in permissions}),
        "signed": bool(_safe(apk.is_signed, False)),
        "cert_sha256": _cert_fingerprints(apk),
    }


# --------------------------------------------------------------------------- public


def parse_apk(path: Path) -> AppInfo:
    """Validate ``path`` and return what its manifest declares. Never runs app code."""
    path = Path(path)
    check_size(path)
    check_magic(path)
    check_archive(path)
    fields = read_manifest(path)
    try:
        return AppInfo(sha256=sha256_file(path), **fields)
    except ValueError as exc:  # pydantic ValidationError is a ValueError
        raise UnreadableApkError("manifest data is invalid") from exc

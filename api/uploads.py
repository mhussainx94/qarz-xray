"""Upload guard (docs/SPEC.md §7).

- Stream the request body straight into a NamedTemporaryFile inside a private temp
  directory (config.UPLOAD_DIR, mode 0700); abort with FILE_TOO_LARGE as soon as
  config.MAX_UPLOAD_BYTES is passed. The multipart body is parsed incrementally, so the
  file is never buffered in memory or in a framework-chosen temp folder.
- The client's filename is never used on disk.
- Always delete the temp file in a finally block (main.py); clean the temp directory on startup.
- Archive checks (ZIP magic, entry count, declared uncompressed size) are done by
  qarzxray.apk_parser before androguard runs.

Public API:
    prepare_upload_dir(folder: Path) -> Path
    clean_upload_dir(folder: Path) -> int          # removes our leftover uploads only
    remove_quietly(path: Path | None) -> None
    async receive_apk(request: Request, folder: Path) -> Path   # raises ApiError
"""

from __future__ import annotations

import contextlib
import tempfile
from pathlib import Path
from typing import IO

from python_multipart.multipart import MultipartParseError, MultipartParser, parse_options_header
from starlette.requests import ClientDisconnect, Request

from api.errors import ApiError
from qarzxray import config

FIELD_NAME = b"file"


# --------------------------------------------------------------------------- temp folder


def prepare_upload_dir(folder: Path) -> Path:
    """Create the private upload folder (owner-only permissions) and return it."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    return folder


def clean_upload_dir(folder: Path) -> int:
    """Delete leftover uploads (files named config.UPLOAD_PREFIX*); return how many."""
    if not folder.is_dir():
        return 0
    removed = 0
    for path in folder.glob(f"{config.UPLOAD_PREFIX}*"):
        if path.is_file() and not path.is_symlink():
            remove_quietly(path)
            removed += 1
    return removed


def remove_quietly(path: Path | None) -> None:
    """Delete a file if it exists; never raise (cleanup must not mask the real result)."""
    if path is None:
        return
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)


# --------------------------------------------------------------------------- multipart


class _FileCollector:
    """Multipart callbacks: write the first part named "file" to ``handle``, nothing else."""

    def __init__(self, handle: IO[bytes]) -> None:
        self.handle = handle
        self.headers: dict[bytes, bytes] = {}
        self._field = b""
        self._value = b""
        self.in_file = False
        self.found = False
        self.complete = False
        self.has_filename = False
        self.size = 0
        self.too_large = False

    def callbacks(self) -> dict[str, object]:
        return {
            "on_part_begin": self.on_part_begin,
            "on_header_field": self.on_header_field,
            "on_header_value": self.on_header_value,
            "on_header_end": self.on_header_end,
            "on_headers_finished": self.on_headers_finished,
            "on_part_data": self.on_part_data,
            "on_part_end": self.on_part_end,
        }

    def on_part_begin(self) -> None:
        self.headers = {}
        self.in_file = False

    def on_header_field(self, data: bytes, start: int, end: int) -> None:
        self._field += data[start:end]

    def on_header_value(self, data: bytes, start: int, end: int) -> None:
        self._value += data[start:end]

    def on_header_end(self) -> None:
        self.headers[self._field.strip().lower()] = self._value.strip()
        self._field = self._value = b""

    def on_headers_finished(self) -> None:
        _, options = parse_options_header(self.headers.get(b"content-disposition", b""))
        # Only a file part counts: a plain text field named "file" has no filename parameter.
        if options.get(b"name") == FIELD_NAME and b"filename" in options and not self.found:
            self.in_file = self.found = True
            self.has_filename = bool(options[b"filename"])

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        if not self.in_file or self.too_large:
            return
        self.size += end - start
        if self.size > config.MAX_UPLOAD_BYTES:
            self.too_large = True
            return
        self.handle.write(data[start:end])

    def on_part_end(self) -> None:
        if self.in_file:
            self.complete = True
            self.in_file = False


def _boundary(request: Request) -> bytes:
    content_type, options = parse_options_header(request.headers.get("content-type"))
    boundary = options.get(b"boundary")
    if content_type != b"multipart/form-data" or not boundary:
        raise ApiError("NO_FILE")
    return boundary


def _check_declared_length(request: Request) -> None:
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > config.MAX_UPLOAD_BYTES + (
        config.MULTIPART_OVERHEAD_BYTES
    ):
        raise ApiError("FILE_TOO_LARGE")


async def receive_apk(request: Request, folder: Path) -> Path:
    """Stream the multipart field "file" to a new temp file in ``folder``; return its path.

    Only a part named "file" that carries a filename parameter counts as the upload.
    Raises ApiError: NO_FILE (no / empty file field, not multipart, broken body) or
    FILE_TOO_LARGE (declared or streamed size over the limit). On any error the partial
    file is deleted before raising; on success the caller must delete the returned path.
    """
    boundary = _boundary(request)
    _check_declared_length(request)
    body_limit = config.MAX_UPLOAD_BYTES + config.MULTIPART_OVERHEAD_BYTES

    handle = tempfile.NamedTemporaryFile(  # noqa: SIM115 — closed below, deleted by caller
        mode="wb",
        prefix=config.UPLOAD_PREFIX,
        suffix=".apk",
        dir=prepare_upload_dir(folder),
        delete=False,
        buffering=config.UPLOAD_CHUNK_BYTES,
    )
    path = Path(handle.name)
    try:
        with handle:
            collector = _FileCollector(handle)
            parser = MultipartParser(boundary, collector.callbacks())
            received = 0
            async for chunk in request.stream():
                received += len(chunk)
                if received > body_limit:
                    raise ApiError("FILE_TOO_LARGE")
                parser.write(chunk)
                if collector.too_large:
                    raise ApiError("FILE_TOO_LARGE")
            parser.finalize()
        if not collector.complete or (collector.size == 0 and not collector.has_filename):
            raise ApiError("NO_FILE")
        return path
    except (MultipartParseError, ClientDisconnect) as exc:
        remove_quietly(path)
        raise ApiError("NO_FILE") from exc
    except BaseException:
        remove_quietly(path)
        raise

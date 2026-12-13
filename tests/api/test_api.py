"""API integration tests (TEST_PLAN §5.1 TC-05/TC-10, §5.2 TC-12–19, §5.5 TC-41–45).

The androguard layer is mocked for success paths (mock_manifest); every invalid input
goes through the real upload guard and archive checks.
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api import uploads
from api.errors import ERRORS, ApiError, error_body
from api.main import API_EXTRA_HEADERS, SECURITY_HEADERS, create_app
from qarzxray import apk_parser, config, scanner
from qarzxray.models import Level, LookupReport, Reason, ScanReport, WhitelistStatus

ERROR_KEYS = {"code", "message_en", "message_ur"}


@pytest.fixture
def upload_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def client(fake_whitelist, upload_dir: Path):
    with TestClient(create_app(upload_dir), raise_server_exceptions=False) as test_client:
        yield test_client


def leftover_files(folder: Path) -> list[Path]:
    return [p for p in folder.iterdir()] if folder.exists() else []


def post_file(client: TestClient, path: Path):
    return client.post("/api/scan", files={"file": (path.name, path.read_bytes())})


def assert_error(response, status: int, code: str) -> dict[str, Any]:
    """TC-45: one error shape everywhere."""
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == ERROR_KEYS
    assert body["error"]["code"] == code
    assert body["error"]["message_en"] and body["error"]["message_ur"]
    assert body == error_body(code)
    return body


def assert_security_headers(response) -> None:
    for name, value in SECURITY_HEADERS.items():
        assert response.headers.get(name) == value, name


# --------------------------------------------------------------------------- health + meta


def test_tc41_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["engine_version"]
    assert body["rules_version"] == scanner.get_rules().version
    assert body["whitelist_as_of"] == "2026-01-01"


def test_tc10_whitelist_meta(client):
    response = client.get("/api/whitelist/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["as_of"] == "2026-01-01"
    assert body["source_url"].startswith("https://")
    assert body["count"] == 3
    assert {"source", "pdf_filename", "retrieved_on"} <= set(body)


# --------------------------------------------------------------------------- lookup


@pytest.mark.parametrize("params", [{}, {"q": ""}, {"q": "   "}, {"q": "\t\n"}])
def test_tc05_blank_query(client, params):
    assert_error(client.get("/api/lookup", params=params), 400, "EMPTY_QUERY")


@pytest.mark.parametrize(
    ("query", "status", "query_type"),
    [
        ("Test Lender", WhitelistStatus.LISTED, "name"),
        ("Tst Lendr", WhitelistStatus.POSSIBLE_MATCH, "name"),
        ("Quick Paisa Now", WhitelistStatus.NOT_LISTED, "name"),
        ("pk.demo.cash", WhitelistStatus.LISTED, "package"),
        (
            "https://play.google.com/store/apps/details?id=pk.test.lender&hl=en&gl=PK",
            WhitelistStatus.LISTED,
            "play_url",
        ),
    ],
)
def test_lookup_returns_lookup_report(client, query, status, query_type):
    response = client.get("/api/lookup", params={"q": query})
    assert response.status_code == 200
    report = LookupReport.model_validate(response.json())
    assert report.whitelist.status == status
    assert report.query_type == query_type
    assert report.status_text_en and report.status_text_ur


# --------------------------------------------------------------------------- scan: success


@pytest.mark.parametrize(
    ("fixture", "level", "reason"),
    [
        ("listed_clean", Level.GREEN, Reason.LISTED_CLEAN),
        ("listed_risky", Level.ORANGE, Reason.LISTED_RISKY),
        ("unlisted_harasser", Level.RED, Reason.NOT_LISTED),
        ("impersonator", Level.RED, Reason.IMPERSONATION),
        ("repack", Level.RED, Reason.NOT_OFFICIAL_BUILD),
    ],
)
def test_tc44_scan_success_validates(
    client, upload_dir, tmp_path, apk_files, mock_manifest, fixture, level, reason
):
    fields = mock_manifest(fixture)
    response = post_file(client, apk_files.with_manifest(tmp_path))
    assert response.status_code == 200, response.text
    report = ScanReport.model_validate(response.json())
    assert report.verdict.level == level
    assert report.verdict.reason == reason
    assert report.app.package == fields["package"]
    assert report.meta.duration_ms >= 0
    assert leftover_files(upload_dir) == []


def test_scan_with_extra_form_fields(client, tmp_path, apk_files, mock_manifest):
    mock_manifest("listed_clean")
    path = apk_files.with_manifest(tmp_path)
    response = client.post(
        "/api/scan",
        data={"note": "x" * 100},
        files={"file": ("../../etc/evil name.apk", path.read_bytes())},
    )
    assert response.status_code == 200
    assert response.json()["verdict"]["reason"] == "LISTED_CLEAN"


def test_tc52_attacker_label_is_returned_as_plain_data(client, tmp_path, apk_files, monkeypatch):
    label = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    fields = {
        "package": "pk.unknown.thing",
        "label": label,
        "version_name": None,
        "version_code": None,
        "min_sdk": None,
        "target_sdk": None,
        "permissions": [],
        "signed": True,
        "cert_sha256": [],
    }
    monkeypatch.setattr(apk_parser, "read_manifest", lambda path: dict(fields))
    response = post_file(client, apk_files.with_manifest(tmp_path))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["app"]["label"] == label
    assert label not in response.json()["verdict"]["title_en"]


@pytest.mark.parametrize(
    ("manifest", "changes", "reason"),
    [
        ("demo_red", {}, Reason.NOT_LISTED),
        ("demo_clean_unlisted", {"label": "Test Lendr"}, Reason.IMPERSONATION),
    ],
)
def test_real_apk_through_the_api_without_mocks(
    client, upload_dir, real_apk, manifest, changes, reason
):
    """Upload guard, archive checks, real androguard parse, verdict and cleanup together."""
    response = post_file(client, real_apk(manifest, **changes))
    assert response.status_code == 200, response.text
    report = ScanReport.model_validate(response.json())
    assert report.verdict.level == Level.RED
    assert report.verdict.reason == reason
    assert_security_headers(response)
    assert leftover_files(upload_dir) == []


# --------------------------------------------------------------------------- scan: errors


def test_tc12_not_an_apk(client, bad_apks):
    assert_error(post_file(client, bad_apks["not_apk"]), 415, "NOT_AN_APK")


def test_tc13_empty_file(client, bad_apks):
    assert_error(post_file(client, bad_apks["empty"]), 415, "NOT_AN_APK")


def test_tc15_no_manifest(client, bad_apks):
    assert_error(post_file(client, bad_apks["no_manifest"]), 422, "UNREADABLE_APK")


def test_unparseable_manifest(client, tmp_path, apk_files):
    assert_error(post_file(client, apk_files.with_manifest(tmp_path)), 422, "UNREADABLE_APK")


def test_tc16_many_entries(client, bad_apks):
    assert_error(post_file(client, bad_apks["many_entries"]), 422, "SUSPICIOUS_ARCHIVE")


def test_tc17_bomb_is_not_decompressed(client, bad_apks, monkeypatch):
    def never(path):
        raise AssertionError("androguard must not run on a suspicious archive")

    monkeypatch.setattr(apk_parser, "read_manifest", never)
    assert_error(post_file(client, bad_apks["bomb"]), 422, "SUSPICIOUS_ARCHIVE")


def _raw_multipart(disposition: str, content: bytes) -> tuple[bytes, dict[str, str]]:
    boundary = "qxboundary"
    body = (
        (
            f"--{boundary}\r\nContent-Disposition: form-data; {disposition}\r\n"
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode()
        + content
        + f"\r\n--{boundary}--\r\n".encode()
    )
    return body, {"content-type": f"multipart/form-data; boundary={boundary}"}


@pytest.mark.parametrize(
    "request_kwargs",
    [
        pytest.param({}, id="no body"),
        pytest.param({"data": {"file": "not a file"}, "files": {"x": ("a", b"")}}, id="text"),
        pytest.param({"files": {"upload": ("a.apk", b"PK\x03\x04")}}, id="wrong field"),
        pytest.param({"json": {"file": "x"}}, id="json"),
        pytest.param(
            dict(
                zip(
                    ("content", "headers"),
                    _raw_multipart('name="file"; filename=""', b""),
                    strict=True,
                )
            ),
            id="browser empty file input",
        ),
        pytest.param(
            {
                "content": b'--b\r\nContent-Disposition: form-data; name="file"\r\n\r\nPK\x03',
                "headers": {"content-type": "multipart/form-data; boundary=b"},
            },
            id="truncated body",
        ),
        pytest.param(
            {"content": b"garbage", "headers": {"content-type": "multipart/form-data"}},
            id="no boundary",
        ),
    ],
)
def test_tc19_no_file(client, upload_dir, request_kwargs):
    assert_error(client.post("/api/scan", **request_kwargs), 400, "NO_FILE")
    assert leftover_files(upload_dir) == []


def test_file_field_without_filename_is_not_a_file(client, bad_apks):
    body, headers = _raw_multipart('name="file"', bad_apks["not_apk"].read_bytes())
    assert_error(client.post("/api/scan", content=body, headers=headers), 400, "NO_FILE")


def test_only_the_first_file_part_is_used(client, bad_apks, tmp_path, apk_files, mock_manifest):
    mock_manifest("listed_clean")
    good = apk_files.with_manifest(tmp_path)
    response = client.post(
        "/api/scan",
        files=[
            ("file", ("a.apk", good.read_bytes())),
            ("file", ("b.apk", bad_apks["not_apk"].read_bytes())),
        ],
    )
    assert response.status_code == 200


def test_scan_timeout_is_unreadable_and_cleans_up(client, upload_dir, bad_apks, monkeypatch):
    monkeypatch.setattr(config, "SCAN_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(scanner, "scan_apk", lambda path: time.sleep(0.5))
    assert_error(post_file(client, bad_apks["not_apk"]), 422, "UNREADABLE_APK")
    assert leftover_files(upload_dir) == []


def test_hung_scans_keep_their_slot_until_the_thread_ends(
    fake_whitelist, upload_dir, bad_apks, monkeypatch
):
    """A timed-out worker thread cannot be killed, so it keeps its slot; when every slot is
    held, new scans get 429 at once instead of piling up threads (SPEC §7 threat review)."""
    import threading

    monkeypatch.setattr(config, "SCAN_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(config, "MAX_CONCURRENT_SCANS", 1)
    release = threading.Event()
    finished = threading.Event()

    def stuck(path):
        release.wait(5)
        finished.set()
        raise apk_parser.NotAnApkError("done")

    monkeypatch.setattr(scanner, "scan_apk", stuck)
    with TestClient(create_app(upload_dir), raise_server_exceptions=False) as test_client:
        assert_error(post_file(test_client, bad_apks["not_apk"]), 422, "UNREADABLE_APK")
        assert_error(post_file(test_client, bad_apks["not_apk"]), 429, "RATE_LIMITED")
        release.set()
        assert finished.wait(5)
        time.sleep(0.2)  # the event loop frees the slot when the thread's future completes
        assert_error(post_file(test_client, bad_apks["not_apk"]), 415, "NOT_AN_APK")
    assert leftover_files(upload_dir) == []


# --------------------------------------------------------------------------- TC-14 size cap


def _asgi_post(app, chunks, headers: dict[str, str]) -> tuple[int, int]:
    """POST /api/scan straight through ASGI; returns (status, number of chunks read)."""
    source = iter(chunks)
    read = 0
    messages: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        nonlocal read
        chunk = next(source, None)
        if chunk is None:
            return {"type": "http.request", "body": b"", "more_body": False}
        read += 1
        return {"type": "http.request", "body": chunk, "more_body": True}

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/scan",
        "raw_path": b"/api/scan",
        "query_string": b"",
        "root_path": "",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }
    asyncio.run(app(scope, receive, send))
    start = next(m for m in messages if m["type"] == "http.response.start")
    return start["status"], read


def _oversized_stream(total_chunks: int):
    head, _ = _raw_multipart('name="file"; filename="big.apk"', b"")
    yield head[: head.index(b"\r\n\r\n") + 4] + config.ZIP_MAGIC
    chunk = b"\x00" * (1024 * 1024)
    for _ in range(total_chunks):
        yield chunk


def test_tc14_oversized_stream_is_aborted_early(fake_whitelist, upload_dir):
    total = config.MAX_UPLOAD_BYTES // (1024 * 1024) + 50  # 150 MB on offer
    headers = {"content-type": "multipart/form-data; boundary=qxboundary"}  # no length
    status, read = _asgi_post(create_app(upload_dir), _oversized_stream(total), headers)
    assert status == 413
    assert read < total  # stopped reading soon after the 100 MB mark
    assert leftover_files(upload_dir) == []


def test_tc14_declared_length_over_limit_is_refused_before_reading(fake_whitelist, upload_dir):
    headers = {
        "content-type": "multipart/form-data; boundary=qxboundary",
        "content-length": str(config.MAX_UPLOAD_BYTES + config.MULTIPART_OVERHEAD_BYTES + 1),
    }
    status, read = _asgi_post(create_app(upload_dir), _oversized_stream(5), headers)
    assert status == 413
    assert read == 0


def test_tc14_small_cap_through_client(client, upload_dir, monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 1024)
    response = client.post("/api/scan", files={"file": ("a.apk", config.ZIP_MAGIC + b"0" * 2048)})
    assert_error(response, 413, "FILE_TOO_LARGE")
    assert leftover_files(upload_dir) == []


def test_body_over_limit_in_other_fields_is_refused(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 1024)
    monkeypatch.setattr(config, "MULTIPART_OVERHEAD_BYTES", 1024)
    response = client.post("/api/scan", data={"padding": "x" * 5000}, files={"file": ("a", b"")})
    assert_error(response, 413, "FILE_TOO_LARGE")


def test_streamed_body_over_limit_in_other_fields_is_refused(
    fake_whitelist, upload_dir, monkeypatch
):
    """No Content-Length: the running byte count stops a body padded with a text field."""
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 1024)
    monkeypatch.setattr(config, "MULTIPART_OVERHEAD_BYTES", 1024)
    head = b'--qxboundary\r\nContent-Disposition: form-data; name="padding"\r\n\r\n'
    chunks = [head] + [b"x" * 1024] * 10
    headers = {"content-type": "multipart/form-data; boundary=qxboundary"}
    status, read = _asgi_post(create_app(upload_dir), chunks, headers)
    assert status == 413
    assert read < len(chunks)
    assert leftover_files(upload_dir) == []


def test_malformed_multipart_is_no_file(fake_whitelist, upload_dir):
    chunks = [b"--qxboundary\r\nthis header line has no colon\r\n\r\nx\r\n--qxboundary--\r\n"]
    headers = {"content-type": "multipart/form-data; boundary=qxboundary"}
    status, _ = _asgi_post(create_app(upload_dir), chunks, headers)
    assert status == 400
    assert leftover_files(upload_dir) == []


# --------------------------------------------------------------------------- TC-18 cleanup


def test_tc18_upload_dir_is_empty_after_errors_and_success(
    client, upload_dir, bad_apks, tmp_path, apk_files, mock_manifest
):
    for name in ("not_apk", "empty", "no_manifest", "many_entries", "bomb"):
        assert post_file(client, bad_apks[name]).status_code in (415, 422)
    mock_manifest("listed_clean")
    assert post_file(client, apk_files.with_manifest(tmp_path)).status_code == 200
    assert leftover_files(upload_dir) == []


def test_startup_cleans_only_our_leftovers(fake_whitelist, upload_dir):
    upload_dir.mkdir(parents=True)
    stale = upload_dir / f"{config.UPLOAD_PREFIX}stale.apk"
    stale.write_bytes(b"old upload")
    other = upload_dir / "keep.txt"
    other.write_text("not ours")
    with TestClient(create_app(upload_dir)):
        assert not stale.exists()
        assert other.exists()
    assert upload_dir.stat().st_mode & 0o777 == 0o700


def test_clean_upload_dir_without_folder(tmp_path):
    assert uploads.clean_upload_dir(tmp_path / "missing") == 0
    uploads.remove_quietly(None)
    uploads.remove_quietly(tmp_path / "missing.apk")


def test_unexpected_error_while_receiving_removes_partial_file(upload_dir, monkeypatch):
    class Boom(Exception):
        pass

    class FakeRequest:
        headers = {"content-type": "multipart/form-data; boundary=b"}

        async def stream(self):
            yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a"\r\n\r\nPK'
            raise Boom

    with pytest.raises(Boom):
        asyncio.run(uploads.receive_apk(FakeRequest(), upload_dir))
    assert leftover_files(upload_dir) == []


# --------------------------------------------------------------------------- TC-42/43/45


def test_tc42_internal_error_is_generic(client, monkeypatch):
    def explode(query):
        raise RuntimeError("secret internal detail /etc/passwd")

    monkeypatch.setattr(scanner, "lookup", explode)
    response = client.get("/api/lookup", params={"q": "Test Lender"})
    body = assert_error(response, 500, "INTERNAL")
    text = response.text
    assert "Traceback" not in text and "secret" not in text and "RuntimeError" not in text
    assert body["error"]["message_en"] == ERRORS["INTERNAL"].message_en
    assert_security_headers(response)


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/api/health", {}),
        ("get", "/api/whitelist/meta", {}),
        ("get", "/api/lookup", {"params": {"q": "Test Lender"}}),
        ("get", "/api/lookup", {}),
        ("post", "/api/scan", {}),
        ("get", "/", {}),
        ("get", "/does-not-exist.txt", {}),
        ("put", "/api/health", {}),
    ],
)
def test_tc43_security_headers_on_every_response(client, method, path, kwargs):
    response = getattr(client, method)(path, **kwargs)
    assert_security_headers(response)
    if path.startswith("/api/"):
        assert response.headers.get("cache-control") == API_EXTRA_HEADERS["Cache-Control"]


def test_root_serves_the_web_client(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_api_docs_are_disabled(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


@pytest.mark.parametrize("code", sorted(ERRORS))
def test_tc45_every_code_has_the_same_shape(code):
    body = error_body(code)
    assert set(body) == {"error"}
    assert set(body["error"]) == ERROR_KEYS
    assert body["error"]["code"] == code
    assert ApiError(code).status == ERRORS[code].status


def test_unknown_error_code_becomes_internal():
    assert error_body("NOPE")["error"]["code"] == "INTERNAL"
    error = ApiError("NOPE")
    assert error.code == "INTERNAL" and error.status == 500


def test_status_codes_match_spec():
    expected = {
        "EMPTY_QUERY": 400,
        "NO_FILE": 400,
        "FILE_TOO_LARGE": 413,
        "NOT_AN_APK": 415,
        "SUSPICIOUS_ARCHIVE": 422,
        "UNREADABLE_APK": 422,
        "RATE_LIMITED": 429,
        "INTERNAL": 500,
    }
    assert {code: info.status for code, info in ERRORS.items()} == expected

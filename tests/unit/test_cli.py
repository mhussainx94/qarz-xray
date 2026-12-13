"""CLI (SPEC §5, TEST_PLAN §5.7 TC-60–62): commands, exit codes and untrusted output."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from qarzxray import apk_parser, cli, scanner
from qarzxray.models import LookupReport, ScanReport

pytestmark = pytest.mark.usefixtures("fake_whitelist")

runner = CliRunner()
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def run(*args: str):
    return runner.invoke(cli.app, list(args))


def manifest_for(name: str) -> dict:
    fields = json.loads((FIXTURES / f"appinfo_{name}.json").read_text(encoding="utf-8"))
    fields.pop("sha256")
    return fields


# --------------------------------------------------------------------------- lookup


def test_tc60_lookup_json_listed():
    result = run("lookup", "Test Lender", "--json")
    assert result.exit_code == cli.EXIT_GREEN
    report = LookupReport.model_validate_json(result.stdout)
    assert report.whitelist.status == "LISTED"


@pytest.mark.parametrize(
    ("query", "code"),
    [
        ("Test Lender", cli.EXIT_GREEN),
        ("Tst Lendr", cli.EXIT_ORANGE),
        ("Quick Paisa Now", cli.EXIT_RED),
        ("pk.unknown.app", cli.EXIT_RED),
        ("https://play.google.com/store/apps/details?id=pk.demo.cash", cli.EXIT_GREEN),
    ],
)
def test_lookup_exit_codes(query, code):
    assert run("lookup", query).exit_code == code


def test_lookup_human_output_in_both_languages():
    english = run("lookup", "Tst Lendr")
    assert "POSSIBLE_MATCH" in english.stdout
    assert "Did you mean" in english.stdout and "Test Lender" in english.stdout
    urdu = run("lookup", "Test Lender", "--lang", "ur")
    assert "LISTED" in urdu.stdout
    assert scanner.lookup("Test Lender").status_text_ur in urdu.stdout


def test_lookup_blank_query_is_input_error():
    result = run("lookup", "   ")
    assert result.exit_code == cli.EXIT_INPUT
    assert "EMPTY_QUERY" in result.stderr
    as_json = run("lookup", "", "--json")
    assert as_json.exit_code == cli.EXIT_INPUT
    assert json.loads(as_json.stdout)["error"]["code"] == "EMPTY_QUERY"


# --------------------------------------------------------------------------- scan


def test_tc61_scan_not_an_apk(bad_apks):
    result = run("scan", str(bad_apks["not_apk"]))
    assert result.exit_code == cli.EXIT_INPUT
    assert "NOT_AN_APK" in result.stderr
    assert "This file is not an APK." in result.stderr
    assert "Traceback" not in result.output


def test_scan_error_in_urdu_and_json(bad_apks):
    urdu = run("scan", str(bad_apks["many_entries"]), "--lang", "ur")
    assert urdu.exit_code == cli.EXIT_INPUT
    assert "SUSPICIOUS_ARCHIVE" in urdu.stderr
    as_json = run("scan", str(bad_apks["empty"]), "--json")
    assert json.loads(as_json.stdout)["error"]["code"] == "NOT_AN_APK"


def test_scan_missing_file(tmp_path):
    result = run("scan", str(tmp_path / "missing.apk"))
    assert result.exit_code == cli.EXIT_INPUT
    assert "File not found." in result.stderr
    folder = run("scan", str(tmp_path))
    assert folder.exit_code == cli.EXIT_INPUT


@pytest.mark.parametrize(
    ("fixture", "code"),
    [
        ("listed_clean", cli.EXIT_GREEN),
        ("listed_risky", cli.EXIT_ORANGE),
        ("unlisted_harasser", cli.EXIT_RED),
        ("impersonator", cli.EXIT_RED),
    ],
)
def test_scan_exit_codes(tmp_path, apk_files, mock_manifest, fixture, code):
    mock_manifest(fixture)
    assert run("scan", str(apk_files.with_manifest(tmp_path))).exit_code == code


def test_scan_json_validates(tmp_path, apk_files, mock_manifest):
    mock_manifest("unlisted_harasser")
    result = run("scan", str(apk_files.with_manifest(tmp_path)), "--json")
    report = ScanReport.model_validate_json(result.stdout)
    assert report.verdict.reason == "NOT_LISTED"


def test_scan_human_output(tmp_path, apk_files, mock_manifest):
    mock_manifest("unlisted_harasser")
    path = str(apk_files.with_manifest(tmp_path))
    english = run("scan", path)
    for text in ("RED · NOT_LISTED", "FastQarz Demo", "What it can do", "[restricted]", "•"):
        assert text in english.stdout
    urdu = run("scan", path, "--lang", "ur")
    assert "یہ ایپ انسٹال نہ کریں۔" in urdu.stdout


def test_scan_output_neutralises_untrusted_label(tmp_path, apk_files, monkeypatch):
    fields = manifest_for("unlisted_harasser")
    fields["label"] = "[bold red]Approved[/] \x1b[2J‮evil"
    fields["version_name"] = None
    monkeypatch.setattr(apk_parser, "read_manifest", lambda path: dict(fields))
    result = run("scan", str(apk_files.with_manifest(tmp_path)))
    assert "[bold red]Approved[/]" in result.stdout  # printed literally, not as markup
    assert "\x1b[2J" not in result.stdout
    assert "‮" not in result.stdout


def test_safe_text_and_csv_cell():
    assert cli.safe_text("a\x00b\nc⁦d") == "a b cd"
    assert cli.safe_text(None) == ""
    assert cli.safe_text("ڈیمو کیش") == "ڈیمو کیش"
    assert cli.csv_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert cli.csv_cell("@x") == "'@x"
    assert cli.csv_cell("Sample Pay") == "Sample Pay"
    assert cli.csv_cell(42) == 42


# --------------------------------------------------------------------------- scan-dir


@pytest.fixture
def apk_folder(tmp_path, apk_files, bad_apks, monkeypatch) -> Path:
    """Two good (mocked) APKs and one bad file."""
    folder = tmp_path / "apks"
    folder.mkdir()
    apk_files.with_manifest(folder, "a_clean.apk")
    apk_files.with_manifest(folder, "b_harasser.APK")
    (folder / "c_bad.apk").write_bytes(bad_apks["not_apk"].read_bytes())
    (folder / "notes.txt").write_text("ignored")
    by_name = {"a_clean.apk": "listed_clean", "b_harasser.APK": "unlisted_harasser"}
    monkeypatch.setattr(
        apk_parser, "read_manifest", lambda path: manifest_for(by_name[Path(path).name])
    )
    return folder


def test_tc62_scan_dir_csv(apk_folder, tmp_path):
    out = tmp_path / "out" / "report.csv"
    result = run("scan-dir", str(apk_folder), "--out", str(out))
    assert result.exit_code == 0
    with out.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["file"] for row in rows] == ["a_clean.apk", "b_harasser.APK", "c_bad.apk"]
    assert rows[0]["level"] == "GREEN" and rows[0]["error"] == ""
    assert rows[1]["level"] == "RED" and "READ_CONTACTS" in rows[1]["findings"]
    assert rows[2]["error"] == "NOT_AN_APK" and rows[2]["level"] == ""
    assert "3 file(s)" in result.stdout


def test_scan_dir_json(apk_folder, tmp_path):
    out = tmp_path / "report.JSON"
    assert run("scan-dir", str(apk_folder), "--out", str(out)).exit_code == 0
    rows = json.loads(out.read_text(encoding="utf-8"))
    assert len(rows) == 3
    assert rows[1]["reason"] == "NOT_LISTED" and rows[1]["score"] >= 70


def test_scan_dir_survives_unexpected_errors(apk_folder, tmp_path, monkeypatch):
    def explode(path):
        raise RuntimeError("boom")

    monkeypatch.setattr(apk_parser, "read_manifest", explode)
    out = tmp_path / "r.csv"
    assert run("scan-dir", str(apk_folder), "--out", str(out)).exit_code == 0
    rows = list(csv.DictReader(out.open(encoding="utf-8-sig", newline="")))
    assert [row["error"] for row in rows] == ["INTERNAL", "INTERNAL", "NOT_AN_APK"]


def test_scan_dir_csv_neutralises_formulas(tmp_path, apk_files, monkeypatch):
    folder = tmp_path / "apks"
    folder.mkdir()
    apk_files.with_manifest(folder, "x.apk")
    fields = manifest_for("unlisted_harasser")
    fields["label"] = '=HYPERLINK("http://example.invalid")'
    monkeypatch.setattr(apk_parser, "read_manifest", lambda path: dict(fields))
    out = tmp_path / "r.csv"
    run("scan-dir", str(folder), "--out", str(out))
    rows = list(csv.DictReader(out.open(encoding="utf-8-sig", newline="")))
    assert rows[0]["label"].startswith("'=")


def test_scan_dir_input_errors(tmp_path):
    bad_out = run("scan-dir", str(tmp_path), "--out", str(tmp_path / "r.txt"))
    assert bad_out.exit_code == cli.EXIT_INPUT
    assert ".csv or .json" in bad_out.stderr
    missing = run("scan-dir", str(tmp_path / "nope"), "--out", str(tmp_path / "r.csv"))
    assert missing.exit_code == cli.EXIT_INPUT
    assert "Folder not found." in missing.stderr


# --------------------------------------------------------------------------- info + serve


def test_whitelist_info():
    result = run("whitelist-info")
    assert result.exit_code == 0
    assert "count: 3" in result.stdout
    assert "as_of: 2026-01-01" in result.stdout
    assert "rules_version:" in result.stdout


def test_serve_starts_uvicorn(monkeypatch):
    import uvicorn

    calls = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: calls.update(app=app, **kwargs))
    result = run("serve", "--host", "0.0.0.0", "--port", "9001")  # noqa: S104
    assert result.exit_code == 0
    assert calls["host"] == "0.0.0.0" and calls["port"] == 9001  # noqa: S104
    assert calls["app"].title == "Qarz X-Ray"


# --------------------------------------------------------------------------- console entry


@pytest.mark.parametrize(
    ("args", "code"),
    [
        (["lookup", "Test Lender"], cli.EXIT_GREEN),
        (["lookup", "Quick Paisa Now"], cli.EXIT_RED),
        (["--help"], 0),
        (["lookup", "--bogus", "x"], cli.EXIT_INPUT),
        (["scan"], cli.EXIT_INPUT),
        (["lookup", "x", "--lang", "fr"], cli.EXIT_INPUT),
        (["whitelist-info"], 0),
    ],
)
def test_console_script_exit_codes(args, code, capsys):
    """The installed `qarzxray` script calls app(); usage errors must exit 3, not 2."""
    with pytest.raises(SystemExit) as info:
        cli.app(args, prog_name="qarzxray")
    assert info.value.code == code


def test_console_script_abort_is_input_error(monkeypatch):
    import typer

    def abort(*args, **kwargs):
        raise typer.Abort()

    monkeypatch.setattr(typer.Typer, "__call__", abort)
    with pytest.raises(SystemExit) as info:
        cli.app(["whitelist-info"])
    assert info.value.code == cli.EXIT_INPUT


def test_cli_texts_are_complete():
    texts = cli.all_texts()
    assert len(texts) == 2 * len(cli.TEXTS)
    assert all(text.strip() for text in texts)

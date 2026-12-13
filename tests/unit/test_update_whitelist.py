"""scripts/update_whitelist.py — row parsing, merging and output (fictional data only)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from qarzxray.models import WhitelistEntry
from qarzxray.whitelist import load_whitelist

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "update_whitelist.py"
_spec = importlib.util.spec_from_file_location("update_whitelist", SCRIPT)
uw = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = uw  # dataclasses look the module up
_spec.loader.exec_module(uw)

PLAY = "https://play.google.com/store/apps/details?id="
CERT = "AB" * 32


def row(*cells, links=(), page=1):
    return uw.RawRow(page, list(cells), list(links))


HEADER = row("S.No", "Name of NBFC", "Name of App", "Play Store Link")


def test_clean_collapses_whitespace_and_joins_urls() -> None:
    assert uw.clean(None) == ""
    assert uw.clean("  Test \n Lender  ") == "Test Lender"
    assert uw.clean("https://play.google.com/store/apps/\ndetails?id=pk.test.lender") == (
        PLAY + "pk.test.lender"
    )


def test_find_columns() -> None:
    assert uw.find_columns(["S.No", "Name of NBFC", "Name of App", "Play Store Link"]) == {
        "nbfc": 1,
        "app": 2,
        "link": 3,
    }
    assert uw.find_columns(["Sr", "Company", "Application", "Category"])["category"] == 3
    assert uw.find_columns(["1", "Test Lender Ltd", PLAY + "pk.a.b"]) is None
    assert uw.find_columns(["Serial", "Something"]) is None


def test_parse_rows_with_header_links_and_merged_cells() -> None:
    rows = [
        HEADER,
        row("1", "Test Lender Ltd", "Test Lender", PLAY + "pk.test.lender&hl=en"),
        row("2", None, "Test Lender Plus", "", links=[PLAY + "pk.test.plus"]),
        row("3", "Demo Finance (Pvt) Ltd", "Demo Cash", "not available"),
        row(None, None, None, None),
        HEADER,  # repeated on the next page
        row("4", "Sample Credit Ltd", "", ""),
        row("5", "Sample Credit Ltd", "Sample Pay", "https://example.com/x"),
    ]
    result = uw.parse_rows(rows)
    assert [(e.nbfc, e.app_name, e.package_id) for e in result.entries] == [
        ("Test Lender Ltd", "Test Lender", "pk.test.lender"),
        ("Test Lender Ltd", "Test Lender Plus", "pk.test.plus"),
        ("Demo Finance (Pvt) Ltd", "Demo Cash", None),
        ("Sample Credit Ltd", "Sample Pay", None),
    ]
    assert all(e.category == "nano" for e in result.entries)
    assert len(result.problems) == 1 and "no app or NBFC" in result.problems[0]


def test_parse_rows_without_header_uses_first_text_cells() -> None:
    rows = [
        row("1", "Test Lender Ltd", "Test Lender", PLAY + "pk.test.lender"),
        row("2", "Demo Finance Ltd", "Demo Cash", "play.google.com/store/apps/details?id=bad id"),
        row("3", "Lonely Name"),
    ]
    result = uw.parse_rows(rows, default_category="other")
    assert [(e.app_name, e.package_id, e.category) for e in result.entries] == [
        ("Test Lender", "pk.test.lender", "other"),
        ("Demo Cash", None, "other"),
        ("Lonely Name", None, "other"),
    ]
    assert result.entries[2].nbfc == "Demo Finance Ltd"  # carried from the row above


def test_parse_rows_reads_category_column() -> None:
    rows = [
        row("Sr", "Company", "Application", "Category"),
        row("1", "Test Lender Ltd", "Test Lender", "Nano Loans"),
        row("2", "Sample Credit Ltd", "Sample Pay", "EWA"),
        row("3", "Demo Finance Ltd", "Demo Cash", ""),
    ]
    result = uw.parse_rows(rows)
    assert [e.category for e in result.entries] == ["nano", "other", "nano"]


def test_first_row_without_anything_reports_problem() -> None:
    result = uw.parse_rows([HEADER, row("1", None, None, PLAY + "pk.x.y")])
    assert result.entries == []
    assert result.problems


def test_merge_keeps_curated_fields_and_drops_duplicates() -> None:
    old = [
        WhitelistEntry(
            nbfc="Old",
            app_name="Test Lender",
            aliases=["ٹیسٹ"],
            category="other",
            package_id="pk.test.lender",
            signing_cert_sha256=[CERT],
        ),
        WhitelistEntry(
            nbfc="Old", app_name="Demo Cash", category="nano", package_id="pk.demo.cash"
        ),
    ]
    new = [
        WhitelistEntry(
            nbfc="New", app_name="Test Lender", category="nano", package_id="pk.test.lender"
        ),
        WhitelistEntry(nbfc="New", app_name="Dup", category="nano", package_id="PK.TEST.LENDER"),
        WhitelistEntry(nbfc="New", app_name="demo  cash", category="nano"),
        WhitelistEntry(nbfc="New", app_name="Brand New", category="nano"),
    ]
    result = uw.merge(new, old)
    first, demo, brand = result.entries
    assert (first.nbfc, first.aliases, first.category) == ("New", ["ٹیسٹ"], "other")
    assert first.signing_cert_sha256 == [CERT]
    assert demo.package_id == "pk.demo.cash"  # matched by name, package kept from old
    assert brand.package_id is None
    assert len(result.problems) == 1 and "duplicate" in result.problems[0]


def test_build_whitelist_updates_meta(load_fixture) -> None:
    existing = load_fixture("whitelist_fake.json")
    entries = [WhitelistEntry(nbfc="N", app_name="A", category="nano", package_id="pk.a.b")]
    wl = uw.build_whitelist(existing, entries, "list.pdf", date(2026, 12, 13))
    assert wl.meta.pdf_filename == "list.pdf"
    assert wl.meta.retrieved_on == date(2026, 12, 13)
    assert wl.meta.source == existing["meta"]["source"]


class FakeTable:
    def __init__(self, texts, bboxes) -> None:
        self._texts = texts
        self.rows = [SimpleNamespace(bbox=b) for b in bboxes]

    def extract(self):
        return self._texts


def test_extract_rows_attaches_links_by_row_position() -> None:
    table = FakeTable(
        [["1", "Test Lender Ltd", "Test Lender", ""], ["2", "Demo Finance", "Demo Cash", ""]],
        [(0, 100, 500, 120), (0, 120, 500, 140)],
    )
    page = SimpleNamespace(
        hyperlinks=[
            {"uri": PLAY + "pk.demo.cash", "top": 125, "bottom": 135},
            {"uri": None, "top": 105, "bottom": 110},
            {"uri": "https://elsewhere.example", "top": 400, "bottom": 410},
        ],
        find_tables=lambda: [table],
    )
    rows = uw.extract_rows(SimpleNamespace(pages=[page]))
    assert [r.links for r in rows] == [[], [PLAY + "pk.demo.cash"]]
    assert rows[1].page == 1


@pytest.mark.parametrize("dry_run", [True, False])
def test_main_writes_valid_whitelist(tmp_path: Path, load_fixture, capsys, dry_run) -> None:
    out = tmp_path / "wl.json"
    out.write_text(json.dumps(load_fixture("whitelist_fake.json")), encoding="utf-8")
    rows = [
        HEADER,
        row("1", "Test Lender Ltd", "Test Lender", PLAY + "pk.test.lender"),
        row("2", "Brand New Ltd", "Brand New", ""),
    ]
    args = [str(tmp_path / "secp.pdf"), "--out", str(out)] + (["--dry-run"] if dry_run else [])
    assert uw.main(args, rows=rows) == 0
    captured = capsys.readouterr()
    assert "no package ID: Brand New" in captured.err
    if dry_run:
        assert json.loads(captured.out)["meta"]["pdf_filename"] == "secp.pdf"
    else:
        wl = load_whitelist(out)
        assert [e.app_name for e in wl.entries] == ["Test Lender", "Brand New"]
        assert wl.entries[0].signing_cert_sha256  # kept from the fixture
        assert out.read_bytes().endswith(b"\n") and b"\r\n" not in out.read_bytes()

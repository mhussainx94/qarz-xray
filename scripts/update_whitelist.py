"""Rebuild data/secp_whitelist.json from SECP's official PDF (docs/SPEC.md §3.1).

Usage:
    python scripts/update_whitelist.py path/to/secp-whitelist.pdf [--out FILE]
                                       [--category nano|other] [--dry-run]

What it does:
    - extracts the table rows with pdfplumber (dev dependency)
    - pulls Play Store links and their package IDs where present (from cell text and from
      the PDF's link annotations that sit on the same row)
    - keeps the existing meta block and updates pdf_filename and retrieved_on
    - keeps hand-curated fields (aliases, category, signing_cert_sha256) of entries that
      already exist, matched by package ID or else by app name
    - writes data/secp_whitelist.json (validated with the same Pydantic model the app uses)
    - prints every row it could not parse, so it can be fixed by hand

Columns are found from the header row ("NBFC" / "company" / "lender", "app" / "application"
/ "platform", "link" / "url" / "play", "category" / "type"); without a recognisable header
the first two text cells of a row are taken as NBFC and app name. A blank NBFC cell (a
merged cell in the PDF) reuses the NBFC from the row above.

Always review the result before committing: the JSON is the source of truth, not the script.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from qarzxray import config
from qarzxray.models import Whitelist, WhitelistEntry
from qarzxray.whitelist import normalize_name, package_from_play_url

PLAY_URL_RE = re.compile(r"(?:https?://)?play\.google\.com/store/apps/details\?[^\s\"'<>]+", re.I)
SERIAL_RE = re.compile(r"^\d{1,4}\.?$")

HEADER_KEYS: dict[str, tuple[str, ...]] = {
    "nbfc": ("nbfc", "company", "lender", "licensee"),
    "app": ("app", "application", "platform"),
    "link": ("link", "url", "play"),
    "category": ("category", "type"),
}


@dataclass
class RawRow:
    """One table row as read from the PDF."""

    page: int
    cells: list[str | None]
    links: list[str] = field(default_factory=list)


@dataclass
class ParseResult:
    entries: list[WhitelistEntry]
    problems: list[str]


# --------------------------------------------------------------------------- PDF reading


def _row_links(hyperlinks: list[dict[str, Any]], bbox: tuple[float, float, float, float]):
    """URIs of link annotations whose vertical centre falls inside the row."""
    _, top, _, bottom = bbox
    found = []
    for link in hyperlinks:
        centre = (float(link.get("top", 0)) + float(link.get("bottom", 0))) / 2
        if top <= centre <= bottom and link.get("uri"):
            found.append(str(link["uri"]))
    return found


def extract_rows(pdf: Any) -> list[RawRow]:
    """All table rows of an opened pdfplumber PDF, with the links that sit on each row."""
    rows: list[RawRow] = []
    for number, page in enumerate(pdf.pages, start=1):
        hyperlinks = list(page.hyperlinks)
        for table in page.find_tables():
            texts = table.extract()
            for row, cells in zip(table.rows, texts, strict=False):
                rows.append(RawRow(number, list(cells), _row_links(hyperlinks, row.bbox)))
    return rows


def read_pdf(path: Path) -> list[RawRow]:
    import pdfplumber  # dev dependency, only needed here

    with pdfplumber.open(path) as pdf:
        return extract_rows(pdf)


# --------------------------------------------------------------------------- row parsing


def clean(cell: str | None) -> str:
    """Collapse whitespace; URLs broken over lines are joined without spaces."""
    if cell is None:
        return ""
    text = " ".join(cell.split())
    if "play.google" in text.lower():
        text = re.sub(r"\s+", "", cell)
    return text


def find_columns(cells: list[str]) -> dict[str, int] | None:
    """Map header names to column indexes, or None if this is not a header row."""
    lowered = [c.lower() for c in cells]
    if any("play.google" in c for c in lowered):
        return None
    columns: dict[str, int] = {}
    for key, words in HEADER_KEYS.items():
        for index, text in enumerate(lowered):
            if index in columns.values():
                continue
            if any(re.search(rf"\b{word}", text) for word in words):
                columns[key] = index
                break
    return columns if {"nbfc", "app"} <= columns.keys() else None


def _is_header_like(cells: list[str]) -> bool:
    text = " ".join(cells).lower()
    return "name of" in text or bool(re.search(r"\bs\.?\s?no\b|\bsr\.?\s?no\b", text))


def _category(text: str, default: str) -> str:
    lowered = text.lower()
    if "nano" in lowered:
        return "nano"
    return "other" if lowered.strip() else default


def parse_rows(rows: list[RawRow], default_category: str = "nano") -> ParseResult:
    """Turn PDF rows into whitelist entries; report rows that could not be parsed."""
    entries: list[WhitelistEntry] = []
    problems: list[str] = []
    columns: dict[str, int] | None = None
    previous_nbfc = ""

    for row in rows:
        cells = [clean(c) for c in row.cells]
        if not any(cells):
            continue
        has_serial = any(SERIAL_RE.match(c) for c in cells)
        maybe_header = not has_serial and (columns is None or _is_header_like(cells))
        header = find_columns(cells) if maybe_header else None
        if header is not None:
            columns = header
            continue
        if _is_header_like(cells):
            continue

        urls = [*row.links, *(m.group(0) for c in cells for m in PLAY_URL_RE.finditer(c))]
        play_urls = [u for u in urls if package_from_play_url(u)]
        url = play_urls[0] if play_urls else None
        package = package_from_play_url(url) if url else None

        category = default_category
        if columns is not None:
            nbfc = cells[columns["nbfc"]] if columns["nbfc"] < len(cells) else ""
            app = cells[columns["app"]] if columns["app"] < len(cells) else ""
            if "category" in columns and columns["category"] < len(cells):
                category = _category(cells[columns["category"]], default_category)
        else:
            texts = [c for c in cells if c and not SERIAL_RE.match(c) and "://" not in c]
            texts = [c for c in texts if "play.google" not in c.lower()]
            nbfc, app = (texts[0], texts[1]) if len(texts) >= 2 else ("", texts[0] if texts else "")

        nbfc = nbfc or previous_nbfc
        if not app or not nbfc:
            problems.append(f"page {row.page}: no app or NBFC name in {row.cells!r}")
            continue
        previous_nbfc = nbfc
        if url and not package:
            problems.append(f"page {row.page}: link without a package ID for {app!r}")
        entries.append(
            WhitelistEntry(
                nbfc=nbfc,
                app_name=app,
                category=category,
                play_store_url=url,
                package_id=package,
            )
        )
    return ParseResult(entries, problems)


# --------------------------------------------------------------------------- merging


def merge(new: list[WhitelistEntry], old: list[WhitelistEntry]) -> ParseResult:
    """Keep curated fields from ``old``; drop duplicate packages from ``new``."""
    by_package = {e.package_id.lower(): e for e in old if e.package_id}
    by_name = {normalize_name(e.app_name): e for e in old}
    merged: list[WhitelistEntry] = []
    problems: list[str] = []
    seen: set[str] = set()

    for entry in new:
        key = entry.package_id.lower() if entry.package_id else None
        if key and key in seen:
            problems.append(f"duplicate package {entry.package_id} ({entry.app_name}) skipped")
            continue
        if key:
            seen.add(key)
        previous = (by_package.get(key) if key else None) or by_name.get(
            normalize_name(entry.app_name)
        )
        if previous is not None:
            entry = entry.model_copy(
                update={
                    "aliases": previous.aliases,
                    "category": previous.category,
                    "signing_cert_sha256": previous.signing_cert_sha256,
                    "package_id": entry.package_id or previous.package_id,
                    "play_store_url": entry.play_store_url or previous.play_store_url,
                }
            )
        merged.append(entry)
    return ParseResult(merged, problems)


def build_whitelist(
    existing: dict[str, Any], entries: list[WhitelistEntry], pdf_name: str, today: date
) -> Whitelist:
    """The new whitelist: existing meta with pdf_filename and retrieved_on updated."""
    meta = dict(existing.get("meta", {}))
    meta["pdf_filename"] = pdf_name
    meta["retrieved_on"] = today.isoformat()
    return Whitelist.model_validate({"meta": meta, "entries": [e.model_dump() for e in entries]})


# --------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None, rows: list[RawRow] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pdf", type=Path, help="SECP whitelist PDF")
    parser.add_argument("--out", type=Path, default=config.WHITELIST_PATH)
    parser.add_argument("--category", choices=("nano", "other"), default="nano")
    parser.add_argument("--dry-run", action="store_true", help="print, do not write")
    args = parser.parse_args(argv)

    existing = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else {}
    old_entries = [WhitelistEntry.model_validate(e) for e in existing.get("entries", [])]

    parsed = parse_rows(rows if rows is not None else read_pdf(args.pdf), args.category)
    merged = merge(parsed.entries, old_entries)
    whitelist = build_whitelist(existing, merged.entries, args.pdf.name, date.today())

    output = json.dumps(whitelist.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"
    if args.dry_run:
        sys.stdout.write(output)
    else:
        args.out.write_text(output, encoding="utf-8", newline="\n")

    problems = parsed.problems + merged.problems
    without_package = [e.app_name for e in whitelist.entries if not e.package_id]
    print(
        f"{len(whitelist.entries)} entries, {len(without_package)} without a package ID",
        file=sys.stderr,
    )
    for name in without_package:
        print(f"  no package ID: {name}", file=sys.stderr)
    for problem in problems:
        print(f"  check by hand: {problem}", file=sys.stderr)
    if not args.dry_run:
        print(f"Wrote {args.out}. Review it before committing.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

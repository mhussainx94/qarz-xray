"""Command-line interface (docs/SPEC.md §5) — a Typer app named `app`.

Commands:
    qarzxray lookup "<name | play url | package>" [--json] [--lang en|ur]
    qarzxray scan <file.apk> [--json] [--lang en|ur]
    qarzxray scan-dir <folder> --out report.csv|report.json
    qarzxray whitelist-info
    qarzxray serve [--host 127.0.0.1] [--port 8000]

Exit codes: 0 GREEN / LISTED, 1 ORANGE / POSSIBLE_MATCH, 2 RED / NOT_LISTED, 3 input error.
Command-line usage errors (unknown option, missing argument) also exit 3, not Click's 2,
so a typo is never mistaken for a RED verdict. scan-dir exits 0 once its report is written.
All logic goes through scanner.py; this module only parses arguments and prints.

APK labels, package names and file names are attacker-controlled: they are printed as
plain rich Text (never parsed as markup) with control and bidi-override characters
removed, and CSV cells that a spreadsheet would read as a formula get a leading quote.
"""

from __future__ import annotations

import csv
import json
import sys
import unicodedata
from enum import StrEnum
from pathlib import Path
from typing import Any, NoReturn

import typer
from rich.console import Console
from rich.text import Text

from api.errors import ERRORS, error_body
from qarzxray import scanner
from qarzxray.apk_parser import ApkError
from qarzxray.models import Level, LookupReport, ScanReport, WhitelistStatus

EXIT_GREEN = 0
EXIT_ORANGE = 1
EXIT_RED = 2
EXIT_INPUT = 3

LEVEL_EXIT = {Level.GREEN: EXIT_GREEN, Level.ORANGE: EXIT_ORANGE, Level.RED: EXIT_RED}
STATUS_EXIT = {
    WhitelistStatus.LISTED: EXIT_GREEN,
    WhitelistStatus.POSSIBLE_MATCH: EXIT_ORANGE,
    WhitelistStatus.NOT_LISTED: EXIT_RED,
}
LEVEL_STYLE = {Level.GREEN: "bold green", Level.ORANGE: "bold yellow", Level.RED: "bold red"}
STATUS_STYLE = {
    WhitelistStatus.LISTED: "bold green",
    WhitelistStatus.POSSIBLE_MATCH: "bold yellow",
    WhitelistStatus.NOT_LISTED: "bold red",
}

CSV_FIELDS = [
    "file",
    "error",
    "package",
    "label",
    "version_name",
    "sha256",
    "whitelist_status",
    "level",
    "reason",
    "score",
    "findings",
    "capabilities",
]

# CLI-only texts (English, Urdu). TODO review Urdu: all new.
TEXTS: dict[str, tuple[str, str]] = {
    "app": ("App", "ایپ"),
    "query": ("Query", "تلاش"),
    "can_do": ("What it can do", "یہ کیا کر سکتی ہے"),
    "permissions": ("Permissions it asks for", "یہ کون سی اجازتیں مانگتی ہے"),
    "advice": ("What to do", "آپ کیا کریں"),
    "suggestions": ("Did you mean", "کیا آپ کا مطلب تھا"),
    "score": ("Risk score", "خطرے کا اسکور"),
    "as_of": ("SECP list as of", "SECP کی فہرست بتاریخ"),
    "rules": ("Rules version", "قواعد کا ورژن"),
    "file_not_found": ("File not found.", "فائل نہیں ملی۔"),
    "folder_not_found": ("Folder not found.", "فولڈر نہیں ملا۔"),
    "bad_out": (
        "The output file must end in .csv or .json.",
        "آؤٹ پٹ فائل کا نام .csv یا .json پر ختم ہونا چاہیے۔",
    ),
    "scanned": (
        "Scanned {count} file(s), report written to",
        "{count} فائلیں اسکین ہوئیں، رپورٹ یہاں ہے",
    ),
}


class Lang(StrEnum):
    EN = "en"
    UR = "ur"


class _Typer(typer.Typer):
    """Typer app whose usage errors exit with EXIT_INPUT instead of Click's 2."""

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        kwargs.setdefault("standalone_mode", False)
        try:
            result = super().__call__(*args, **kwargs)
        except typer.TyperException as exc:  # usage errors (Typer's vendored Click)
            show = getattr(exc, "show", None)
            if callable(show):
                show()
            sys.exit(EXIT_INPUT)
        except typer.Abort:
            sys.exit(EXIT_INPUT)
        sys.exit(result if isinstance(result, int) else 0)


app = _Typer(
    name="qarzxray",
    help="Check a Pakistani loan app: SECP whitelist status and a static APK permission scan.",
    add_completion=False,
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)


# --------------------------------------------------------------------------- helpers

_BIDI_CONTROLS = {chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))}


def safe_text(value: object) -> str:
    """Printable form of untrusted text: no control characters, no bidi overrides."""
    text = "" if value is None else str(value)
    return "".join(
        " " if unicodedata.category(ch) == "Cc" else ch for ch in text if ch not in _BIDI_CONTROLS
    )


def csv_cell(value: object) -> object:
    """Neutralise spreadsheet formulas in untrusted strings (CSV injection)."""
    if isinstance(value, str):
        value = safe_text(value)
        if value[:1] in ("=", "+", "-", "@", "\t", "\r"):
            return "'" + value
    return value


def _t(key: str, lang: Lang, **values: object) -> str:
    text = TEXTS[key][0 if lang == Lang.EN else 1]
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text


def _pick(obj: Any, field: str, lang: Lang) -> Any:
    return getattr(obj, f"{field}_{lang.value}")


def _console(stderr: bool = False) -> Console:
    return Console(stderr=stderr, highlight=False, soft_wrap=True)


def _line(console: Console, *parts: str | tuple[str, str]) -> None:
    """Print plain text pieces (optionally styled); nothing is parsed as markup."""
    console.print(Text.assemble(*parts))


def _fail(code: str, lang: Lang, json_out: bool = False) -> NoReturn:
    """Report an input error (an API error code or a TEXTS key) and exit with EXIT_INPUT."""
    if code in ERRORS:
        body = error_body(code)
    else:
        en, ur = TEXTS[code]
        body = {"error": {"code": code.upper(), "message_en": en, "message_ur": ur}}
    if json_out:
        typer.echo(json.dumps(body, ensure_ascii=False, indent=2))
    else:
        error = body["error"]
        message = error["message_en"] if lang == Lang.EN else error["message_ur"]
        _line(_console(stderr=True), (f"{error['code']}: ", "bold red"), message)
    raise typer.Exit(EXIT_INPUT)


def _footer(console: Console, lang: Lang, report: ScanReport | LookupReport) -> None:
    _line(
        console,
        (f"{_t('as_of', lang)}: {report.meta.whitelist_as_of} · ", "dim"),
        (f"{_t('rules', lang)}: {report.meta.rules_version}", "dim"),
    )


def print_lookup(report: LookupReport, lang: Lang) -> None:
    console = _console()
    match = report.whitelist
    _line(console, (f"{_t('query', lang)}: ", "bold"), safe_text(report.query))
    _line(
        console,
        (match.status.value, STATUS_STYLE[match.status]),
        "  ",
        _pick(report, "status_text", lang),
    )
    if match.suggestions:
        names = ", ".join(entry.app_name for entry in match.suggestions)
        _line(console, (f"{_t('suggestions', lang)}: ", "bold"), names)
    _footer(console, lang, report)


def print_scan(report: ScanReport, lang: Lang) -> None:
    console = _console()
    app_info, verdict = report.app, report.verdict
    version = f" {safe_text(app_info.version_name)}" if app_info.version_name else ""
    _line(
        console,
        (f"{_t('app', lang)}: ", "bold"),
        safe_text(app_info.label or "-"),
        f" ({safe_text(app_info.package)}){version}",
    )
    _line(
        console,
        (f"{verdict.level.value} · {verdict.reason.value}", LEVEL_STYLE[verdict.level]),
        f"  {_t('score', lang)}: {verdict.score}/100",
    )
    _line(console, (_pick(verdict, "title", lang), "bold"))
    _line(console, _pick(verdict, "summary", lang))
    if report.capabilities:
        _line(console, "")
        _line(console, (_t("can_do", lang), "bold"))
        for cap in report.capabilities:
            _line(console, ("  ! ", "red"), _pick(cap, "title", lang))
    if report.findings:
        _line(console, "")
        _line(console, (_t("permissions", lang), "bold"))
        for finding in report.findings:
            _line(console, (f"  [{finding.tier.value}] ", "dim"), _pick(finding, "title", lang))
    _line(console, "")
    _line(console, (_t("advice", lang), "bold"))
    for advice in _pick(verdict, "advice", lang):
        _line(console, "  • ", advice)
    _footer(console, lang, report)


def report_row(path: Path, report: ScanReport | None = None, error: str = "") -> dict[str, Any]:
    """One scan-dir row: either a report summary or an error code."""
    row: dict[str, Any] = dict.fromkeys(CSV_FIELDS, "")
    row["file"] = path.name
    row["error"] = error
    if report is not None:
        row.update(
            package=report.app.package,
            label=report.app.label or "",
            version_name=report.app.version_name or "",
            sha256=report.app.sha256,
            whitelist_status=report.whitelist.status.value,
            level=report.verdict.level.value,
            reason=report.verdict.reason.value,
            score=report.verdict.score,
            findings=";".join(f.id for f in report.findings),
            capabilities=";".join(c.id for c in report.capabilities),
        )
    return row


def write_rows(rows: list[dict[str, Any]], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() == ".json":
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return
    # utf-8-sig so spreadsheet apps show Urdu labels correctly
    with out.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_cell(value) for key, value in row.items()})


# --------------------------------------------------------------------------- commands

JSON_OPTION = typer.Option(False, "--json", help="Print the full report as JSON.")
LANG_OPTION = typer.Option(Lang.EN, "--lang", help="Language of the human-readable output.")


@app.command()
def lookup(
    query: str = typer.Argument(..., help="App name, Play Store link or package ID."),
    json_out: bool = JSON_OPTION,
    lang: Lang = LANG_OPTION,
) -> None:
    """Check whether an app is on SECP's approved list (no APK needed)."""
    try:
        report = scanner.lookup(query)
    except scanner.EmptyQueryError as exc:
        _fail(exc.code, lang, json_out)
    if json_out:
        typer.echo(report.model_dump_json(indent=2))
    else:
        print_lookup(report, lang)
    raise typer.Exit(STATUS_EXIT[report.whitelist.status])


@app.command()
def scan(
    file: Path = typer.Argument(..., help="APK file to scan (read statically, never run)."),
    json_out: bool = JSON_OPTION,
    lang: Lang = LANG_OPTION,
) -> None:
    """Scan one APK file and print its verdict."""
    if not file.is_file():
        _fail("file_not_found", lang, json_out)
    try:
        report = scanner.scan_apk(file)
    except ApkError as exc:
        _fail(exc.code, lang, json_out)
    if json_out:
        typer.echo(report.model_dump_json(indent=2))
    else:
        print_scan(report, lang)
    raise typer.Exit(LEVEL_EXIT[report.verdict.level])


@app.command("scan-dir")
def scan_dir(
    folder: Path = typer.Argument(..., help="Folder with .apk files (not searched recursively)."),
    out: Path = typer.Option(..., "--out", help="Report file: .csv or .json."),
) -> None:
    """Scan every .apk file in a folder and write one row per file."""
    if out.suffix.lower() not in {".csv", ".json"}:
        _fail("bad_out", Lang.EN)
    if not folder.is_dir():
        _fail("folder_not_found", Lang.EN)
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".apk")
    rows: list[dict[str, Any]] = []
    for path in files:
        try:
            rows.append(report_row(path, scanner.scan_apk(path)))
        except ApkError as exc:
            rows.append(report_row(path, error=exc.code))
        except Exception:  # noqa: BLE001 — one bad file must never stop the batch
            rows.append(report_row(path, error="INTERNAL"))
    write_rows(rows, out)
    _line(_console(), _t("scanned", Lang.EN, count=len(rows)), ": ", safe_text(out))


@app.command("whitelist-info")
def whitelist_info() -> None:
    """Show where the SECP whitelist comes from and how current it is."""
    meta = scanner.whitelist_meta()
    console = _console()
    for key in ("source", "source_url", "as_of", "pdf_filename", "retrieved_on", "count"):
        value = meta[key] if meta[key] is not None else "-"
        _line(console, (f"{key}: ", "bold"), str(value))
    _line(console, ("rules_version: ", "bold"), scanner.get_rules().version)


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Interface to listen on."),
    port: int = typer.Option(8000, "--port", min=1, max=65535, help="Port to listen on."),
) -> None:
    """Start the web app and API (uvicorn)."""
    import uvicorn

    from api.main import create_app

    uvicorn.run(create_app(), host=host, port=port, log_level="info")


def all_texts() -> list[str]:
    """Every English and Urdu CLI text (used by the wording tests)."""
    return [text for pair in TEXTS.values() for text in pair]


if __name__ == "__main__":  # pragma: no cover
    app(prog_name="qarzxray")

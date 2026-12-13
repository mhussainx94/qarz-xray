"""Command-line interface (docs/SPEC.md §5) — a Typer app named `app`. Phase 2.

Commands:
    qarzxray lookup "<name | play url | package>" [--json] [--lang en|ur]
    qarzxray scan <file.apk> [--json] [--lang en|ur]
    qarzxray scan-dir <folder> --out report.csv|report.json
    qarzxray whitelist-info
    qarzxray serve [--host 127.0.0.1] [--port 8000]

Exit codes: 0 GREEN / LISTED, 1 ORANGE / POSSIBLE_MATCH, 2 RED / NOT_LISTED, 3 input error.
All logic goes through scanner.py; this module only parses arguments and prints.
"""

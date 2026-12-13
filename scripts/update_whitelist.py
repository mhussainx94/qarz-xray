"""Rebuild data/secp_whitelist.json from SECP's official PDF (docs/SPEC.md §3.1). Phase 1.

Usage:
    python scripts/update_whitelist.py path/to/secp-whitelist.pdf

What it does:
    - extracts the table rows with pdfplumber (dev dependency)
    - pulls Play Store links and their package IDs where present
    - keeps the existing meta block and updates pdf_filename and retrieved_on
    - writes data/secp_whitelist.json
    - prints every row it could not parse, so it can be fixed by hand

Always review the result before committing: the JSON is the source of truth, not the script.
"""

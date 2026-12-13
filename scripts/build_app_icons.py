"""Render the installable-app icons (docs/SPEC.md §6.9) from the SVG logos in web/icons/.

Usage:
    python scripts/build_app_icons.py

Writes icon-192.png, icon-512.png, icon-maskable-512.png and apple-touch-icon.png (180 px)
next to logo.svg / logo-maskable.svg. Needs the optional e2e extra (Playwright + Chromium):
    pip install -e ".[e2e]" && python -m playwright install chromium
The PNGs are committed, so this only runs when the logo changes.
"""

from __future__ import annotations

from pathlib import Path

ICONS = Path(__file__).resolve().parents[1] / "web" / "icons"
TARGETS = (
    ("logo.svg", "icon-192.png", 192),
    ("logo.svg", "icon-512.png", 512),
    ("logo.svg", "apple-touch-icon.png", 180),
    ("logo-maskable.svg", "icon-maskable-512.png", 512),
)


def main() -> int:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for source, target, size in TARGETS:
            page = browser.new_page(viewport={"width": size, "height": size})
            svg = (ICONS / source).read_text(encoding="utf-8")
            page.set_content(
                "<style>html,body{margin:0;background:transparent}"
                f"svg{{display:block;width:{size}px;height:{size}px}}</style>{svg}"
            )
            page.screenshot(path=str(ICONS / target), omit_background=True)
            page.close()
            print(f"wrote web/icons/{target}")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Static checks on the web client (SPEC §6, §7; CLAUDE.md rules 2 and 4).

- No HTML-string sinks in the JavaScript (XSS via attacker-controlled labels, TC-52).
- No resource loaded from another origin (no CDNs, no network at runtime).
- Every file the service worker and the manifest name exists.
- Every icon the rules or the UI use is in the self-hosted sprite.
- No hard-coded interface text: every t("key") used in JS exists in the i18n files.
"""

from __future__ import annotations

import json
import re

import pytest
import yaml

from qarzxray import config

WEB = config.WEB_DIR
JS_FILES = sorted((WEB / "js").glob("*.js"))
SINKS = re.compile(
    r"\b(innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval)\b|new Function"
)


def _read(path) -> str:
    return path.read_text(encoding="utf-8")


def _code_only(source: str) -> str:
    """JavaScript without // line comments (the files mention the banned sinks in comments)."""
    return "\n".join(line.split("//", 1)[0] for line in source.splitlines())


@pytest.mark.parametrize("path", JS_FILES + [WEB / "sw.js"], ids=lambda p: p.name)
def test_tc52_no_html_string_sinks_in_javascript(path) -> None:
    assert SINKS.findall(_code_only(_read(path))) == []


def test_index_html_has_no_inline_script_or_style() -> None:
    """The CSP (default-src 'self') blocks inline code, so none may be relied on."""
    html = _read(WEB / "index.html")
    assert re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html) is None
    assert "<style" not in html
    assert re.search(r"\sstyle=", html) is None
    assert re.search(r"\son[a-z]+=", html) is None


@pytest.mark.parametrize("name", ["index.html", "css/styles.css", "manifest.webmanifest"])
def test_no_cross_origin_resources(name: str) -> None:
    text = _read(WEB / name)
    assert re.findall(r"(?:src|href)=\"(?:https?:)?//", text) == []
    assert re.findall(r"url\(\s*[\"']?(?:https?:)?//", text) == []
    assert "@import" not in text


def test_javascript_fetches_only_same_origin_paths() -> None:
    for path in JS_FILES:
        for target in re.findall(r"fetch\(\s*[`\"']([^`\"']*)", _read(path)):
            assert not re.match(r"(?:https?:)?//", target), (path.name, target)


def test_service_worker_shell_files_exist() -> None:
    source = _read(WEB / "sw.js")
    shell = re.search(r"const SHELL = \[(.*?)\];", source, re.S)
    assert shell, "SHELL list not found in sw.js"
    files = re.findall(r"\"([^\"]+)\"", shell.group(1))
    missing = [f for f in files if f != "./" and not (WEB / f).is_file()]
    assert missing == []
    for path in JS_FILES:
        assert f"js/{path.name}" in files, f"sw.js does not cache js/{path.name}"
    assert re.search(r"CACHE_VERSION = \"qarzxray-shell-v\d+\"", source)


def test_manifest_icons_exist_and_include_maskable() -> None:
    manifest = json.loads(_read(WEB / "manifest.webmanifest"))
    assert manifest["start_url"] == "/" and manifest["display"] == "standalone"
    sizes = {icon["sizes"] for icon in manifest["icons"]}
    assert {"192x192", "512x512"} <= sizes
    assert any(icon.get("purpose") == "maskable" for icon in manifest["icons"])
    for icon in manifest["icons"]:
        assert (WEB / icon["src"]).is_file(), icon["src"]


def _sprite_ids() -> set[str]:
    return set(re.findall(r'<symbol id="([a-z0-9-]+)"', _read(WEB / "icons" / "lucide-sprite.svg")))


def test_sprite_has_every_rule_icon() -> None:
    data = yaml.safe_load(config.RULES_PATH.read_text(encoding="utf-8"))
    used = {item["icon"] for section in ("permissions", "capabilities") for item in data[section]}
    assert used - _sprite_ids() == set()


def test_sprite_has_every_ui_icon() -> None:
    source = _read(WEB / "js" / "render.js")
    used = set(re.findall(r'icon\("([a-z0-9-]+)"', source))
    for table in re.findall(r"_ICON = \{([^}]*)\}", source):
        used |= set(re.findall(r'"([a-z-]+)"', table))
    assert used, "no icons found in render.js"
    assert used - _sprite_ids() == set()


def test_fonts_and_licences_are_self_hosted() -> None:
    css = _read(WEB / "css" / "styles.css")
    for font in re.findall(r'url\("\.\./(fonts/[^"]+)"\)', css):
        assert (WEB / font).is_file(), font
    assert (WEB / "fonts" / "LICENSE-Inter-OFL.txt").is_file()
    assert (WEB / "fonts" / "LICENSE-NotoNastaliqUrdu-OFL.txt").is_file()
    assert (WEB / "icons" / "LICENSE-lucide.txt").is_file()


def test_every_interface_key_used_in_code_exists() -> None:
    keys = set(json.loads(_read(WEB / "i18n" / "en.json")))
    html = _read(WEB / "index.html")
    used = set(re.findall(r'data-i18n(?:-[a-z-]+)?="([^"]+)"', html))
    for path in JS_FILES:
        used |= set(re.findall(r'\bt[f]?\(\s*"([a-z_.A-Z]+)"', _read(path)))
    assert used - keys == set()


def test_dynamic_interface_keys_exist() -> None:
    """Keys built at runtime: verdict levels, lookup statuses, tiers, error hints."""
    keys = set(json.loads(_read(WEB / "i18n" / "en.json")))
    expected = {f"verdict.level.{level}" for level in ("RED", "ORANGE", "GREEN")}
    expected |= {f"lookup.status.{s}" for s in ("LISTED", "POSSIBLE_MATCH", "NOT_LISTED")}
    expected |= {f"tier.{tier}" for tier in ("restricted", "high", "explain")}
    expected |= {"error.hint.default", "error.hint.offline"}
    assert expected - keys == set()

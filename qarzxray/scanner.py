"""Single entry point used by the API and the CLI (docs/SPEC.md §2.3, §2.4).

Public API:
    scan_apk(path: Path) -> ScanReport
    scan_app(app: AppInfo, started: float | None = None) -> ScanReport   # no APK needed
    lookup(query: str) -> LookupReport      # detects name / play_url / package
    detect_query(query: str) -> tuple[QueryType, str]
    clean_query(query: str | None) -> str
    versions() -> dict                      # engine, rules and whitelist versions
    whitelist_meta() -> dict                # source, dates, entry count
    get_whitelist() / get_rules() / clear_cache()
    EmptyQueryError                         # code EMPTY_QUERY

Flow for scan_apk: parse_apk -> whitelist match (package) + impersonation check (label)
-> rules.evaluate -> verdict.decide -> ScanReport with ReportMeta (duration_ms, versions).
parse_apk's ApkError subclasses propagate unchanged; each carries the API error ``code``.

Loads the whitelist and the rules once and caches them (paths read from config at first
use; clear_cache() reloads). Contains no web or CLI code.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from qarzxray import __version__, config
from qarzxray.apk_parser import parse_apk
from qarzxray.explain import status_text
from qarzxray.models import (
    AppInfo,
    LookupReport,
    QueryType,
    ReportMeta,
    ScanReport,
    Whitelist,
    WhitelistStatus,
)
from qarzxray.rules import RuleSet, evaluate, load_rules
from qarzxray.verdict import decide
from qarzxray.whitelist import (
    find_similar_app,
    is_package_id,
    load_whitelist,
    lookup_by_name,
    lookup_by_package,
    package_from_play_url,
)


class EmptyQueryError(ValueError):
    """The lookup query is missing or blank."""

    code = "EMPTY_QUERY"


# --------------------------------------------------------------------------- cached data


@lru_cache(maxsize=1)
def get_whitelist() -> Whitelist:
    """The SECP whitelist from config.WHITELIST_PATH, loaded once."""
    return load_whitelist(config.WHITELIST_PATH)


@lru_cache(maxsize=1)
def get_rules() -> RuleSet:
    """The permission rules from config.RULES_PATH, loaded once."""
    return load_rules(config.RULES_PATH)


def clear_cache() -> None:
    """Forget the cached whitelist and rules (next call reloads them from config paths)."""
    get_whitelist.cache_clear()
    get_rules.cache_clear()


# --------------------------------------------------------------------------- helpers


def versions() -> dict[str, Any]:
    """Engine, rules and whitelist versions (GET /api/health)."""
    return {
        "engine_version": __version__,
        "rules_version": get_rules().version,
        "whitelist_as_of": get_whitelist().meta.as_of,
    }


def whitelist_meta() -> dict[str, Any]:
    """Whitelist source, dates and entry count (GET /api/whitelist/meta)."""
    whitelist = get_whitelist()
    meta = whitelist.meta
    return {
        "source": meta.source,
        "source_url": meta.source_url,
        "as_of": meta.as_of,
        "pdf_filename": meta.pdf_filename,
        "retrieved_on": meta.retrieved_on,
        "count": len(whitelist.entries),
    }


def _meta(started: float) -> ReportMeta:
    info = versions()
    return ReportMeta(
        engine_version=info["engine_version"],
        rules_version=info["rules_version"],
        whitelist_as_of=info["whitelist_as_of"],
        duration_ms=max(0, round((time.perf_counter() - started) * 1000)),
        generated_at=datetime.now(UTC),
    )


def clean_query(query: str | None) -> str:
    """Strip the query and cut it to config.MAX_QUERY_CHARS (bounds fuzzy-matching work)."""
    return (query or "").strip()[: config.MAX_QUERY_CHARS].strip()


def detect_query(query: str) -> tuple[QueryType, str]:
    """Classify a lookup query; returns the type and the cleaned value to look up.

    A Play Store details link yields its package (play_url); a bare package ID is a
    package query; anything else, including other URLs, is a name query. The query is
    stripped and cut to config.MAX_QUERY_CHARS. Raises EmptyQueryError if blank.
    """
    text = clean_query(query)
    if not text:
        raise EmptyQueryError("query is empty")
    package = package_from_play_url(text)
    if package is not None:
        return QueryType.PLAY_URL, package
    if is_package_id(text):
        return QueryType.PACKAGE, text
    return QueryType.NAME, text


# --------------------------------------------------------------------------- public


def lookup(query: str) -> LookupReport:
    """Whitelist status for an app name, Play Store link or package ID (no APK)."""
    started = time.perf_counter()
    query_type, value = detect_query(query)
    whitelist = get_whitelist()
    if query_type == QueryType.NAME:
        match = lookup_by_name(whitelist, value)
    else:
        match = lookup_by_package(whitelist, value)
    texts = status_text(match.status, match.entry)
    return LookupReport(
        query=clean_query(query),
        query_type=query_type,
        whitelist=match,
        **texts,
        meta=_meta(started),
    )


def scan_app(app: AppInfo, started: float | None = None) -> ScanReport:
    """The full report for an already-parsed app: whitelist, rules, verdict, meta."""
    started = time.perf_counter() if started is None else started
    whitelist = get_whitelist()
    match = lookup_by_package(whitelist, app.package)
    similar = None
    if match.status != WhitelistStatus.LISTED:
        similar = find_similar_app(whitelist, app.label)
        match = match.model_copy(update={"similar_to": similar})
    findings, capabilities, other = evaluate(get_rules(), app.permissions)
    verdict = decide(app, match, similar, findings, capabilities)
    return ScanReport(
        app=app,
        whitelist=match,
        findings=findings,
        capabilities=capabilities,
        other_permissions=other,
        verdict=verdict,
        meta=_meta(started),
    )


def scan_apk(path: Path) -> ScanReport:
    """Statically parse an APK and return its report. Raises apk_parser.ApkError on bad input."""
    started = time.perf_counter()
    app = parse_apk(Path(path))
    return scan_app(app, started)

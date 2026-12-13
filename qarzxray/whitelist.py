"""SECP whitelist loading and matching (docs/SPEC.md §3.1, §3.3).

Public API:
    load_whitelist(path: Path = config.WHITELIST_PATH) -> Whitelist      # meta + entries
    package_from_play_url(url: str) -> str | None
    is_package_id(text: str) -> bool
    name_score(a: str, b: str) -> float                                   # 0-100
    lookup_by_package(whitelist, package: str) -> WhitelistMatch          # exact
    lookup_by_name(whitelist, name: str) -> WhitelistMatch                # names + aliases, fuzzy
    find_similar_app(whitelist, label: str) -> WhitelistEntry | None      # impersonation check

Rules:
    - APKs are matched by package ID only (ADR-7). Name similarity is used only to detect
      impersonation (config.IMPERSONATION_THRESHOLD).
    - Names and aliases (including Urdu) are compared case- and whitespace-insensitively
      with rapidfuzz; thresholds come from config.py.
    - The score is rapidfuzz's normalised Levenshtein similarity (x100), taking the better of
      the plain and the word-sorted comparison. Plain indel ratios (fuzz.ratio / WRatio) were
      rejected: they rate "Tst Lendr" vs "Test Lender" at 90, which would make a misspelling
      count as LISTED (TEST_PLAN TC-03 expects POSSIBLE_MATCH).
    - package_from_play_url accepts play.google.com/store/apps/details?id=... with any extra
      query parameters, and returns None for anything else.
    - Validate the JSON with Pydantic on load and fail loudly on bad data.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from rapidfuzz.distance import Levenshtein

from qarzxray import config
from qarzxray.models import Whitelist, WhitelistEntry, WhitelistMatch, WhitelistStatus

PLAY_HOST = "play.google.com"
PLAY_PATH = "/store/apps/details"
_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")


class WhitelistError(ValueError):
    """The whitelist file is missing, not JSON, or fails validation."""


# --------------------------------------------------------------------------- loading


def load_whitelist(path: Path = config.WHITELIST_PATH) -> Whitelist:
    """Read and validate the whitelist JSON. Raises WhitelistError with the reason."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WhitelistError(f"cannot read whitelist {path}: {exc}") from exc
    try:
        return Whitelist.model_validate(raw)
    except ValueError as exc:
        raise WhitelistError(f"invalid whitelist {path}: {exc}") from exc


# --------------------------------------------------------------------------- parsing input


def is_package_id(text: str) -> bool:
    """True for a bare Android package name such as ``pk.example.app``."""
    return bool(_PACKAGE_RE.match(text.strip()))


def package_from_play_url(url: str) -> str | None:
    """Return the package from a Play Store details link, or None for anything else."""
    text = url.strip()
    if not text:
        return None
    if "://" not in text:
        text = "https://" + text
    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    if parts.scheme.lower() not in {"http", "https"}:
        return None
    if (parts.hostname or "").lower() != PLAY_HOST:
        return None
    if parts.path.rstrip("/") != PLAY_PATH:
        return None
    ids = parse_qs(parts.query).get("id", [])
    if len(ids) != 1 or not is_package_id(ids[0]):
        return None
    return ids[0].strip()


# --------------------------------------------------------------------------- scoring


def normalize_name(text: str) -> str:
    """Case-fold, drop punctuation, collapse whitespace. Works for Urdu script too."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    kept = "".join(" " if unicodedata.category(ch).startswith(("P", "S")) else ch for ch in folded)
    return " ".join(kept.split())


def name_score(a: str, b: str) -> float:
    """Similarity of two names, 0-100, ignoring case, spacing, punctuation and word order."""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    plain = Levenshtein.normalized_similarity(na, nb)
    by_words = Levenshtein.normalized_similarity(
        " ".join(sorted(na.split())), " ".join(sorted(nb.split()))
    )
    return round(max(plain, by_words) * 100, 1)


def _entry_score(entry: WhitelistEntry, name: str) -> float:
    return max(name_score(name, candidate) for candidate in [entry.app_name, *entry.aliases])


def _ranked(whitelist: Whitelist, name: str) -> list[tuple[float, WhitelistEntry]]:
    """Entries by best name/alias score, highest first; ties by app name for determinism."""
    scored = [(_entry_score(entry, name), entry) for entry in whitelist.entries]
    return sorted(scored, key=lambda pair: (-pair[0], pair[1].app_name.casefold()))


# --------------------------------------------------------------------------- lookups


def lookup_by_package(whitelist: Whitelist, package: str) -> WhitelistMatch:
    """Exact package-ID match (case-insensitive). LISTED with score 100, or NOT_LISTED."""
    wanted = package.strip().lower()
    for entry in whitelist.entries:
        if entry.package_id and entry.package_id.lower() == wanted:
            return WhitelistMatch(status=WhitelistStatus.LISTED, entry=entry, score=100.0)
    return WhitelistMatch(status=WhitelistStatus.NOT_LISTED, score=0.0)


def lookup_by_name(whitelist: Whitelist, name: str) -> WhitelistMatch:
    """Fuzzy match against app names and aliases (SPEC §3.3 lookup table)."""
    ranked = _ranked(whitelist, name)
    if not ranked:
        return WhitelistMatch(status=WhitelistStatus.NOT_LISTED, score=0.0)
    best_score, best_entry = ranked[0]
    if best_score >= config.NAME_MATCH_THRESHOLD:
        return WhitelistMatch(status=WhitelistStatus.LISTED, entry=best_entry, score=best_score)
    if best_score >= config.NAME_SUGGEST_THRESHOLD:
        suggestions = [entry for score, entry in ranked if score >= config.NAME_SUGGEST_THRESHOLD][
            : config.MAX_SUGGESTIONS
        ]
        return WhitelistMatch(
            status=WhitelistStatus.POSSIBLE_MATCH, score=best_score, suggestions=suggestions
        )
    return WhitelistMatch(status=WhitelistStatus.NOT_LISTED, score=best_score)


def find_similar_app(whitelist: Whitelist, label: str | None) -> WhitelistEntry | None:
    """The approved app whose name or alias the label resembles (score >= threshold)."""
    if not label or not label.strip():
        return None
    ranked = _ranked(whitelist, label)
    if ranked and ranked[0][0] >= config.IMPERSONATION_THRESHOLD:
        return ranked[0][1]
    return None

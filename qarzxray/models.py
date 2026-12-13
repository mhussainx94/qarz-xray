"""Domain models (docs/SPEC.md §3.4) — Pydantic v2.

Models:
    AppInfo, Finding, Capability, WhitelistEntry, WhitelistMatch, Verdict,
    ScanReport, LookupReport, ReportMeta
    (plus WhitelistMeta and Whitelist, the parsed form of data/secp_whitelist.json, §3.1)

Enumerations (str Enum):
    Tier            restricted | high | explain
    Severity        high | medium | low          (capabilities)
    Level           RED | ORANGE | GREEN
    Reason          NOT_OFFICIAL_BUILD | IMPERSONATION | NOT_LISTED | LISTED_RISKY | LISTED_CLEAN
    WhitelistStatus LISTED | POSSIBLE_MATCH | NOT_LISTED
    QueryType       name | play_url | package

Rules:
    - Every user-facing text field comes in pairs: *_en and *_ur.
    - Reports carry schema_version = config.REPORT_SCHEMA_VERSION.
    - Models are the API's response schemas, so field names follow SPEC §3.4 and §4 exactly.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from qarzxray import config

_SHA256_HEX = re.compile(r"^[0-9A-F]{64}$")


def normalize_sha256(value: str) -> str:
    """Return a SHA-256 fingerprint as uppercase, colon-free hex; raise ValueError if invalid."""
    cleaned = value.replace(":", "").replace(" ", "").strip().upper()
    if not _SHA256_HEX.match(cleaned):
        raise ValueError(f"not a SHA-256 fingerprint: {value!r}")
    return cleaned


# --------------------------------------------------------------------------- enums


class Tier(StrEnum):
    RESTRICTED = "restricted"
    HIGH = "high"
    EXPLAIN = "explain"


class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Level(StrEnum):
    RED = "RED"
    ORANGE = "ORANGE"
    GREEN = "GREEN"


class Reason(StrEnum):
    NOT_OFFICIAL_BUILD = "NOT_OFFICIAL_BUILD"
    IMPERSONATION = "IMPERSONATION"
    NOT_LISTED = "NOT_LISTED"
    LISTED_RISKY = "LISTED_RISKY"
    LISTED_CLEAN = "LISTED_CLEAN"


class WhitelistStatus(StrEnum):
    LISTED = "LISTED"
    POSSIBLE_MATCH = "POSSIBLE_MATCH"
    NOT_LISTED = "NOT_LISTED"


class QueryType(StrEnum):
    NAME = "name"
    PLAY_URL = "play_url"
    PACKAGE = "package"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- APK


class AppInfo(_Model):
    """What the static parser read from an APK. Label and package are attacker-controlled."""

    package: str
    label: str | None = None
    version_name: str | None = None
    version_code: int | None = None
    min_sdk: int | None = None
    target_sdk: int | None = None
    permissions: list[str] = Field(default_factory=list)
    sha256: str
    signed: bool
    cert_sha256: list[str] = Field(default_factory=list)

    @field_validator("cert_sha256")
    @classmethod
    def _certs(cls, value: list[str]) -> list[str]:
        return [normalize_sha256(v) for v in value]


# --------------------------------------------------------------------------- rules output


class Finding(_Model):
    id: str
    permission: str
    tier: Tier
    category: str
    icon: str
    title_en: str
    title_ur: str
    why_en: str
    why_ur: str
    source: str


class Capability(_Model):
    id: str
    severity: Severity
    icon: str
    title_en: str
    title_ur: str
    why_en: str
    why_ur: str
    source: str
    triggered_by: list[str]


# --------------------------------------------------------------------------- whitelist


class WhitelistEntry(_Model):
    nbfc: str = Field(min_length=1)
    app_name: str = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    category: Literal["nano", "other"]
    play_store_url: str | None = None
    package_id: str | None = None
    signing_cert_sha256: list[str] | None = None

    @field_validator("signing_cert_sha256")
    @classmethod
    def _certs(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return [normalize_sha256(v) for v in value]


class WhitelistMeta(_Model):
    source: str
    source_url: str
    as_of: date
    pdf_filename: str | None = None
    retrieved_on: date | None = None
    curated_by: str | None = None
    notes: str | None = None


class Whitelist(_Model):
    """Parsed data/secp_whitelist.json."""

    meta: WhitelistMeta
    entries: list[WhitelistEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_packages(self) -> Whitelist:
        seen: set[str] = set()
        for entry in self.entries:
            if entry.package_id is None:
                continue
            key = entry.package_id.lower()
            if key in seen:
                raise ValueError(f"duplicate package_id in whitelist: {entry.package_id}")
            seen.add(key)
        return self


class WhitelistMatch(_Model):
    status: WhitelistStatus
    entry: WhitelistEntry | None = None
    score: float = 0.0
    similar_to: WhitelistEntry | None = None
    suggestions: list[WhitelistEntry] = Field(default_factory=list)


# --------------------------------------------------------------------------- verdict + reports


class Verdict(_Model):
    level: Level
    reason: Reason
    score: int = Field(ge=0, le=100)
    title_en: str
    title_ur: str
    summary_en: str
    summary_ur: str
    advice_en: list[str]
    advice_ur: list[str]


class ReportMeta(_Model):
    engine_version: str
    rules_version: str
    whitelist_as_of: date
    duration_ms: int = Field(ge=0)
    generated_at: datetime


class ScanReport(_Model):
    schema_version: str = config.REPORT_SCHEMA_VERSION
    kind: Literal["apk_scan"] = "apk_scan"
    app: AppInfo
    whitelist: WhitelistMatch
    findings: list[Finding]
    capabilities: list[Capability]
    other_permissions: list[str]
    verdict: Verdict
    meta: ReportMeta


class LookupReport(_Model):
    schema_version: str = config.REPORT_SCHEMA_VERSION
    kind: Literal["lookup"] = "lookup"
    query: str
    query_type: QueryType
    whitelist: WhitelistMatch
    status_text_en: str
    status_text_ur: str
    meta: ReportMeta

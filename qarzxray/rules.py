"""Permission rules engine (docs/SPEC.md §3.2).

Public API:
    load_rules(path: Path = config.RULES_PATH) -> RuleSet
    normalize_permission(permission: str) -> str | None
    normalize_permissions(permissions: Iterable[str]) -> list[str]
        # full "android.permission.X" names, de-duplicated, sorted
    evaluate(rules: RuleSet, permissions: Iterable[str])
        -> tuple[list[Finding], list[Capability], list[str]]
        # findings, capabilities, other_permissions

Rules:
    - Accept both "android.permission.X" and "X" (short form matched case-insensitively).
    - Permissions not in the rules file go to other_permissions and do not affect the verdict.
    - A capability fires when every permission in requires_all is present AND, if
      requires_any is given, at least one of those is present. Record triggered_by.
    - Validate the YAML on load: every permission rule and capability needs id, tier or
      severity, icon, title_en, title_ur, why_en, why_ur and a source that exists in sources.

Ordering (deterministic): findings by tier (restricted, high, explain), then file order;
capabilities by severity (high, medium, low), then file order; triggered_by uses short ids
in the order requires_all then requires_any.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from qarzxray import config
from qarzxray.models import Capability, Finding, Severity, Tier

ANDROID_PREFIX = "android.permission."

_TIER_ORDER = {Tier.RESTRICTED: 0, Tier.HIGH: 1, Tier.EXPLAIN: 2}
_SEVERITY_ORDER = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}


class RulesError(ValueError):
    """The rules file is missing, not YAML, or fails validation."""


# --------------------------------------------------------------------------- normalisation


def normalize_permission(permission: str) -> str | None:
    """``READ_SMS`` / ``read_sms`` / ``android.permission.READ_SMS`` -> the full name.

    Custom permissions (anything with a dot that is not android.permission.*) are kept
    unchanged. Blank strings return None.
    """
    text = permission.strip()
    if not text:
        return None
    if text.lower().startswith(ANDROID_PREFIX):
        return ANDROID_PREFIX + text[len(ANDROID_PREFIX) :].upper()
    if "." in text:
        return text
    return ANDROID_PREFIX + text.upper()


def normalize_permissions(permissions: Iterable[str]) -> list[str]:
    """Normalise, de-duplicate and sort a permission list."""
    return sorted({p for p in (normalize_permission(raw) for raw in permissions) if p})


def short_id(permission: str) -> str:
    """``android.permission.READ_SMS`` -> ``READ_SMS``; custom names are returned unchanged."""
    full = normalize_permission(permission) or ""
    return full[len(ANDROID_PREFIX) :] if full.startswith(ANDROID_PREFIX) else full


# --------------------------------------------------------------------------- rule models


class _Text(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    icon: str = Field(min_length=1)
    title_en: str = Field(min_length=1)
    title_ur: str = Field(min_length=1)
    why_en: str = Field(min_length=1)
    why_ur: str = Field(min_length=1)
    source: str = Field(min_length=1)


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    url: str = Field(min_length=1)


class PermissionRule(_Text):
    permission: str
    tier: Tier
    category: str = Field(min_length=1)

    @model_validator(mode="after")
    def _permission_matches_id(self) -> PermissionRule:
        if normalize_permission(self.permission) != ANDROID_PREFIX + self.id.upper():
            raise ValueError(f"rule {self.id}: permission {self.permission!r} does not match id")
        self.permission = ANDROID_PREFIX + self.id.upper()
        return self

    def to_finding(self) -> Finding:
        return Finding(
            id=self.id,
            permission=self.permission,
            tier=self.tier,
            category=self.category,
            icon=self.icon,
            title_en=self.title_en,
            title_ur=self.title_ur,
            why_en=self.why_en,
            why_ur=self.why_ur,
            source=self.source,
        )


class CapabilityRule(_Text):
    severity: Severity
    requires_all: list[str] = Field(default_factory=list)
    requires_any: list[str] = Field(default_factory=list)

    @field_validator("requires_all", "requires_any")
    @classmethod
    def _full_names(cls, value: list[str]) -> list[str]:
        names = [normalize_permission(p) for p in value]
        if any(n is None for n in names):
            raise ValueError("blank permission in capability requirements")
        return [n for n in names if n]

    @model_validator(mode="after")
    def _has_requirements(self) -> CapabilityRule:
        if not self.requires_all and not self.requires_any:
            raise ValueError(f"capability {self.id} has no requirements")
        return self

    def triggered(self, present: set[str]) -> list[str] | None:
        """Short ids that make this capability fire, or None if it does not fire."""
        if not all(p in present for p in self.requires_all):
            return None
        any_hits = [p for p in self.requires_any if p in present]
        if self.requires_any and not any_hits:
            return None
        return [short_id(p) for p in [*self.requires_all, *any_hits]]

    def to_capability(self, triggered_by: list[str]) -> Capability:
        return Capability(
            id=self.id,
            severity=self.severity,
            icon=self.icon,
            title_en=self.title_en,
            title_ur=self.title_ur,
            why_en=self.why_en,
            why_ur=self.why_ur,
            source=self.source,
            triggered_by=triggered_by,
        )


class RuleSet(BaseModel):
    """Parsed data/permission_rules.yaml."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1)
    sources: dict[str, Source]
    permissions: list[PermissionRule]
    capabilities: list[CapabilityRule]

    @model_validator(mode="after")
    def _consistent(self) -> RuleSet:
        for kind, items in (("permission", self.permissions), ("capability", self.capabilities)):
            ids = [item.id for item in items]
            duplicates = sorted({i for i in ids if ids.count(i) > 1})
            if duplicates:
                raise ValueError(f"duplicate {kind} ids: {duplicates}")
            for item in items:
                if item.source not in self.sources:
                    raise ValueError(f"{kind} {item.id}: unknown source {item.source!r}")
        return self

    def by_permission(self) -> dict[str, PermissionRule]:
        return {rule.permission: rule for rule in self.permissions}


# --------------------------------------------------------------------------- loading


def load_rules(path: Path = config.RULES_PATH) -> RuleSet:
    """Read and validate the rules YAML. Raises RulesError with the reason."""
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise RulesError(f"cannot read rules {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise RulesError(f"invalid rules {path}: top level must be a mapping")
    try:
        return RuleSet.model_validate(raw)
    except ValueError as exc:
        raise RulesError(f"invalid rules {path}: {exc}") from exc


# --------------------------------------------------------------------------- evaluation


def evaluate(
    rules: RuleSet, permissions: Iterable[str]
) -> tuple[list[Finding], list[Capability], list[str]]:
    """Findings, capabilities and other (unrated) permissions for a permission list."""
    present = normalize_permissions(permissions)
    present_set = set(present)
    rated = rules.by_permission()

    matched = [rule for rule in rules.permissions if rule.permission in present_set]
    matched.sort(key=lambda rule: _TIER_ORDER[rule.tier])  # stable: keeps file order
    findings = [rule.to_finding() for rule in matched]

    capabilities: list[Capability] = []
    for cap in rules.capabilities:
        triggered_by = cap.triggered(present_set)
        if triggered_by is not None:
            capabilities.append(cap.to_capability(triggered_by))
    capabilities.sort(key=lambda c: _SEVERITY_ORDER[c.severity])

    other = [p for p in present if p not in rated]
    return findings, capabilities, other

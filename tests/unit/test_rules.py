"""Rules engine: loading, normalisation, findings and capabilities (TEST_PLAN §5.3)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from qarzxray import config
from qarzxray.models import Severity, Tier
from qarzxray.rules import (
    RulesError,
    evaluate,
    load_rules,
    normalize_permission,
    normalize_permissions,
    short_id,
)

# SPEC §3.2 tier table.
RESTRICTED = [
    "READ_CONTACTS",
    "WRITE_CONTACTS",
    "READ_EXTERNAL_STORAGE",
    "READ_MEDIA_IMAGES",
    "READ_MEDIA_VIDEO",
    "MANAGE_EXTERNAL_STORAGE",
]
HIGH = [
    "READ_SMS",
    "RECEIVE_SMS",
    "SEND_SMS",
    "READ_CALL_LOG",
    "WRITE_CALL_LOG",
    "CALL_PHONE",
    "RECORD_AUDIO",
    "GET_ACCOUNTS",
    "SYSTEM_ALERT_WINDOW",
    "QUERY_ALL_PACKAGES",
    "REQUEST_INSTALL_PACKAGES",
]
EXPLAIN = ["CAMERA", "ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION", "READ_PHONE_STATE"]
CAPABILITIES = [
    "text_your_contacts",
    "upload_contacts",
    "read_bank_sms",
    "upload_photos",
    "call_your_contacts",
    "screen_overlay",
]


def full(short: str) -> str:
    return f"android.permission.{short}"


def cap_ids(capabilities) -> list[str]:
    return [c.id for c in capabilities]


# --------------------------------------------------------------------------- TC-28 loading


def test_tc28_rules_file_matches_spec(rules) -> None:
    by_tier = {tier: [r.id for r in rules.permissions if r.tier == tier] for tier in Tier}
    assert by_tier[Tier.RESTRICTED] == RESTRICTED
    assert by_tier[Tier.HIGH] == HIGH
    assert by_tier[Tier.EXPLAIN] == EXPLAIN
    assert [c.id for c in rules.capabilities] == CAPABILITIES
    assert rules.version
    assert set(rules.sources) == {"secp", "model"}


def test_tc28_every_rule_has_all_text_fields(rules) -> None:
    for item in [*rules.permissions, *rules.capabilities]:
        for field in ("title_en", "title_ur", "why_en", "why_ur", "icon"):
            assert getattr(item, field).strip(), f"{item.id}.{field} is empty"
        assert item.source in rules.sources


def test_tc28_restricted_rules_cite_secp(rules) -> None:
    for rule in rules.permissions:
        assert (rule.source == "secp") == (rule.tier == Tier.RESTRICTED), rule.id


def _write(tmp_path: Path, data) -> Path:
    path = tmp_path / "rules.yaml"
    path.write_text(data if isinstance(data, str) else yaml.safe_dump(data), encoding="utf-8")
    return path


def _raw() -> dict:
    return yaml.safe_load(config.RULES_PATH.read_text(encoding="utf-8"))


def test_tc28_invalid_yaml_fails_loudly(tmp_path: Path) -> None:
    with pytest.raises(RulesError, match="cannot read"):
        load_rules(_write(tmp_path, "permissions: [unclosed"))


def test_missing_rules_file_fails_loudly(tmp_path: Path) -> None:
    with pytest.raises(RulesError, match="cannot read"):
        load_rules(tmp_path / "missing.yaml")


def test_non_mapping_rules_fail(tmp_path: Path) -> None:
    with pytest.raises(RulesError, match="mapping"):
        load_rules(_write(tmp_path, "- just\n- a list\n"))


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d["permissions"][0].pop("title_ur"), "title_ur"),
        (lambda d: d["permissions"][0].update(why_en=""), "why_en"),
        (lambda d: d["permissions"][0].update(source="blog"), "unknown source"),
        (lambda d: d["permissions"][0].update(tier="medium"), "tier"),
        (lambda d: d["permissions"][0].update(permission="android.permission.X"), "does not match"),
        (lambda d: d["permissions"].append(dict(d["permissions"][0])), "duplicate permission"),
        (lambda d: d["capabilities"][0].pop("icon"), "icon"),
        (lambda d: d["capabilities"][0].update(severity="extreme"), "severity"),
        (lambda d: d["capabilities"][0].update(source="nowhere"), "unknown source"),
        (lambda d: d["capabilities"][0].update(requires_all=[]), "no requirements"),
        (lambda d: d["capabilities"][0].update(requires_all=["READ_SMS", " "]), "blank"),
        (lambda d: d["capabilities"][0].update(extra_field=1), "extra"),
    ],
)
def test_tc28_invalid_rules_fail_loudly(tmp_path: Path, mutate, message: str) -> None:
    data = _raw()
    mutate(data)
    with pytest.raises(RulesError, match=message):
        load_rules(_write(tmp_path, data))


# --------------------------------------------------------------------------- normalisation


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("READ_SMS", "android.permission.READ_SMS"),
        ("read_sms", "android.permission.READ_SMS"),
        ("  android.permission.READ_SMS ", "android.permission.READ_SMS"),
        ("ANDROID.PERMISSION.read_sms", "android.permission.READ_SMS"),
        ("com.vendor.permission.C2D_MESSAGE", "com.vendor.permission.C2D_MESSAGE"),
        ("", None),
        ("   ", None),
    ],
)
def test_normalize_permission(raw: str, expected: str | None) -> None:
    assert normalize_permission(raw) == expected


def test_short_id() -> None:
    assert short_id("android.permission.READ_SMS") == "READ_SMS"
    assert short_id("read_sms") == "READ_SMS"
    assert short_id("com.vendor.permission.X") == "com.vendor.permission.X"


def test_tc27_edge_cases(rules, load_fixture) -> None:
    cases = load_fixture("perms_edge.json")["cases"]

    assert normalize_permissions(cases["duplicates"]) == [full("READ_CONTACTS")]
    findings, _, _ = evaluate(rules, cases["duplicates"])
    assert [f.id for f in findings] == ["READ_CONTACTS"]

    assert normalize_permissions(cases["mixed_forms"]) == [
        full("READ_CALL_LOG"),
        full("READ_SMS"),
        full("SEND_SMS"),
    ]
    findings, _, _ = evaluate(rules, cases["mixed_forms"])
    assert sorted(f.id for f in findings) == ["READ_CALL_LOG", "READ_SMS", "SEND_SMS"]

    findings, capabilities, other = evaluate(rules, cases["custom"])
    assert findings == [] and capabilities == []
    assert other == [
        full("INTERNET"),
        "com.vendor.permission.C2D_MESSAGE",
        "pk.test.lender.permission.INTERNAL",
    ]

    assert evaluate(rules, cases["empty"]) == ([], [], [])


# --------------------------------------------------------------------------- findings


@pytest.mark.parametrize("perm", RESTRICTED)
def test_tc21_restricted_alone(rules, perm: str) -> None:
    findings, _, other = evaluate(rules, [full(perm)])
    assert len(findings) == 1
    assert findings[0].id == perm
    assert findings[0].permission == full(perm)
    assert findings[0].tier == Tier.RESTRICTED
    assert findings[0].source == "secp"
    assert other == []


@pytest.mark.parametrize("perm", HIGH)
def test_tc22_high_alone(rules, perm: str) -> None:
    findings, _, _ = evaluate(rules, [perm])
    assert len(findings) == 1
    assert findings[0].tier == Tier.HIGH


@pytest.mark.parametrize("perm", EXPLAIN)
def test_tc23_explain_alone(rules, perm: str) -> None:
    findings, capabilities, _ = evaluate(rules, [perm])
    assert len(findings) == 1
    assert findings[0].tier == Tier.EXPLAIN
    assert capabilities == []


def test_findings_ordered_by_tier(rules) -> None:
    findings, _, _ = evaluate(rules, ["CAMERA", "SEND_SMS", "READ_CONTACTS"])
    assert [f.tier for f in findings] == [Tier.RESTRICTED, Tier.HIGH, Tier.EXPLAIN]


# --------------------------------------------------------------------------- capabilities


def test_tc24_text_your_contacts(rules) -> None:
    _, capabilities, _ = evaluate(rules, ["READ_CONTACTS", "SEND_SMS"])
    assert cap_ids(capabilities) == ["text_your_contacts"]
    assert capabilities[0].triggered_by == ["READ_CONTACTS", "SEND_SMS"]
    assert capabilities[0].severity == Severity.HIGH


def test_tc25_requires_all(rules) -> None:
    _, capabilities, _ = evaluate(rules, ["READ_CONTACTS"])
    assert "text_your_contacts" not in cap_ids(capabilities)
    assert capabilities == []


def test_tc26_upload_photos_requires_any(rules) -> None:
    _, capabilities, _ = evaluate(rules, ["READ_MEDIA_IMAGES", "INTERNET"])
    assert cap_ids(capabilities) == ["upload_photos"]
    assert capabilities[0].triggered_by == ["INTERNET", "READ_MEDIA_IMAGES"]


def test_upload_photos_needs_internet_and_one_storage_permission(rules) -> None:
    assert evaluate(rules, ["READ_MEDIA_IMAGES"])[1] == []
    assert evaluate(rules, ["INTERNET"])[1] == []
    _, capabilities, _ = evaluate(
        rules, ["INTERNET", "READ_EXTERNAL_STORAGE", "MANAGE_EXTERNAL_STORAGE"]
    )
    assert capabilities[0].triggered_by == [
        "INTERNET",
        "READ_EXTERNAL_STORAGE",
        "MANAGE_EXTERNAL_STORAGE",
    ]


def test_screen_overlay_single_permission(rules) -> None:
    _, capabilities, _ = evaluate(rules, ["SYSTEM_ALERT_WINDOW"])
    assert cap_ids(capabilities) == ["screen_overlay"]


def test_fixture_profiles(rules, load_fixture) -> None:
    clean = evaluate(rules, load_fixture("perms_clean.json")["permissions"])
    assert [f.tier for f in clean[0]] == [Tier.EXPLAIN, Tier.EXPLAIN]
    assert clean[1] == []
    assert clean[2] == [full("INTERNET")]

    contacts = evaluate(rules, load_fixture("perms_contacts.json")["permissions"])
    assert [f.id for f in contacts[0]] == ["READ_CONTACTS"]
    assert cap_ids(contacts[1]) == ["upload_contacts"]

    harasser = evaluate(rules, load_fixture("perms_harasser.json")["permissions"])
    assert [f.id for f in harasser[0]] == [
        "READ_CONTACTS",
        "READ_EXTERNAL_STORAGE",
        "READ_SMS",
        "SEND_SMS",
        "CALL_PHONE",
    ]
    assert cap_ids(harasser[1]) == [
        "text_your_contacts",
        "upload_contacts",
        "read_bank_sms",
        "upload_photos",
        "call_your_contacts",
    ]


def test_capabilities_sorted_by_severity(rules, tmp_path: Path) -> None:
    data = _raw()
    data["capabilities"][0]["severity"] = "low"  # text_your_contacts
    data["capabilities"][1]["severity"] = "medium"  # upload_contacts
    custom = load_rules(_write(tmp_path, data))
    _, capabilities, _ = evaluate(custom, ["READ_CONTACTS", "SEND_SMS", "INTERNET", "READ_SMS"])
    assert cap_ids(capabilities) == ["read_bank_sms", "upload_contacts", "text_your_contacts"]

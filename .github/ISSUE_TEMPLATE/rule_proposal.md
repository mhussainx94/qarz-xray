---
name: Permission rule proposal
about: Propose a new or changed permission rule or capability in data/permission_rules.yaml
title: "rule: "
labels: rules
---

<!--
Rules must be factual and sourced. User-facing text may never contain "scam", "fraud",
"fake", "دھوکہ" or "فراڈ" (docs/SPEC.md §3.3). See CONTRIBUTING.md → "Proposing a
permission rule" for every field.
-->

**Kind**
- [ ] New permission rule
- [ ] Change to an existing rule (id: ...)
- [ ] New capability (a combination of permissions)

**Android permission(s)** (full names, e.g. `android.permission.READ_CALL_LOG`)

**Proposed tier or severity**
- Permission tier: `restricted` (SECP restricts it for lending apps) / `high` (harassment or surveillance) / `explain` (often legitimate)
- Capability severity: `high` / `medium` / `low`, with `requires_all` / `requires_any`

**Proposed text**

| Field | English | Urdu (a draft is fine; it will be reviewed) |
|---|---|---|
| title | | |
| why | | |

**Source** — why this rule is right (SECP circular or press release, Android documentation, a published report). Links please.

**Real-world example** (optional) — how lending apps have used this access. No personal data.

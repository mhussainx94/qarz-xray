---
name: Bug report
about: Something does not work as described in docs/SPEC.md
title: "bug: "
labels: bug
---

<!--
Please do NOT attach APK files or personal data (phone numbers, contact lists, screenshots
showing other people's names). Describe the app by its package ID instead.
-->

**What happened**
A clear description of the problem.

**Steps to reproduce**
1. Open ...
2. Type / upload ...
3. See ...

**Expected** (link the SPEC section if you can, e.g. docs/SPEC.md §6.4)

**Actual** (exact error text or error code, e.g. `UNREADABLE_APK`)

**Severity** (see docs/TEST_PLAN.md §8)
- [ ] S1 — wrong verdict, crash, data kept after a scan, script injection
- [ ] S2 — a main feature is broken or unusable in Urdu / on a phone
- [ ] S3 — cosmetic or wording issue
- [ ] S4 — polish

**Environment**
- Where: web app on phone / web app on laptop / CLI / Docker
- Browser and version (web) or `python --version` (CLI):
- Language: English / Urdu
- Qarz X-Ray version (`GET /api/health` → `engine_version`, `rules_version`, `whitelist_as_of`):

**Screenshot** (optional, without personal data)

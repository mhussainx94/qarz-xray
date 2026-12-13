# Qarz X-Ray — Test Plan (SQA)

**Version:** 1.0 · 13 December 2026
**Scope:** Everything in `docs/SPEC.md` §1.6 (Must + Should). Could-features are tested only if built.
**Rule:** A feature is not done until its P0 tests pass. Feature freeze: Monday 15 Dec, 22:00.

---

## 1. Objectives

1. The verdict is **correct** for every row of the decision table (SPEC §3.3).
2. The tool is **safe** against hostile input: malformed files, archive abuse, script injection in app labels.
3. The tool is **private**: no upload survives a scan.
4. The experience is **clear** in both English and Urdu on a phone.
5. The demo **cannot fail silently**: every failure path shows a friendly message, and an offline fallback exists.

---

## 2. Strategy

| Level | Tool | Share | What it covers |
|---|---|---|---|
| Unit | pytest | ~70% | rules, whitelist, verdict, score, explain, parser validation |
| API integration | pytest + FastAPI `TestClient` | ~20% | endpoints, error shape, headers, upload guard, cleanup |
| E2E smoke | Playwright (Python) — 3 flows | ~5% | lookup → result, sample report, language switch |
| Manual exploratory | Android phone (Chrome) + laptop | ~5% | RTL, readability, install-to-home-screen, real APKs |

**Coverage gate:** ≥ 80% line coverage on `qarzxray/`.

---

## 3. Environments

| Env | Details |
|---|---|
| Dev | Laptop (Kali or WSL), Python 3.11+, `qarzxray serve` on 127.0.0.1:8000 |
| CI | GitHub Actions, ubuntu-latest, Python 3.11 + 3.12 |
| Mobile | Android phone, Chrome, same Wi-Fi (`--host 0.0.0.0`) or deployed link |
| Offline | Laptop with Wi-Fi off — the actual demo condition |

---

## 4. Test data

### 4.1 Committed fixtures (`tests/fixtures/`) — fictional names only

| Fixture | Content |
|---|---|
| `whitelist_fake.json` | 3 entries: "Test Lender" (`pk.test.lender`, with `signing_cert_sha256`), "Demo Cash" (`pk.demo.cash`, no cert, alias "ڈیمو کیش"), "Sample Pay" (`pk.sample.pay`) |
| `perms_clean.json` | INTERNET, CAMERA, ACCESS_COARSE_LOCATION |
| `perms_contacts.json` | INTERNET, READ_CONTACTS |
| `perms_harasser.json` | INTERNET, READ_CONTACTS, SEND_SMS, READ_SMS, READ_EXTERNAL_STORAGE, CALL_PHONE |
| `perms_edge.json` | duplicates, short + full names mixed, custom `com.vendor.permission.X`, empty list |
| `appinfo_*.json` | Ready-made `AppInfo` objects for decision-table tests (no APK needed) |

### 4.2 Generated in tests (`tmp_path`)

- `not_apk.apk` — a text file renamed to `.apk`
- `empty.apk` — 0 bytes
- `no_manifest.apk` — valid ZIP without `AndroidManifest.xml`
- `many_entries.apk` — ZIP with 20,001 tiny entries
- `bomb.apk` — ZIP whose declared uncompressed size exceeds 1 GB (highly compressible data)
- `oversized` — a stream larger than 100 MB (generated, never written to the repo)

### 4.3 Local demo APKs (`demo-apks/`, git-ignored, never committed)

| ID | What | How |
|---|---|---|
| DEMO-GREEN | An approved app | Pulled from your own phone: `adb shell pm path <pkg>` → `adb pull` |
| DEMO-RED | "FastQarz Demo", unlisted package, contacts + SMS + storage | `apktool d` any small APK → edit manifest → `apktool b` |
| DEMO-IMPOSTOR | Label copies an approved app's name, different package | Same as above, label changed |
| DEMO-REPACK | Uses an approved app's package ID, debug-signed | Same as above, package changed, sign with a debug key |

---

## 5. Test cases

Priority: **P0** = must pass before demo · **P1** = should pass · **P2** = nice to have.
Type: U = unit · A = API · E = E2E · M = manual.

### 5.1 Whitelist and lookup

| ID | Feature | Type | Input / steps | Expected | P |
|---|---|---|---|---|---|
| TC-01 | F-01 | U | Name "Test Lender" | `LISTED`, score ≥ 90 | P0 |
| TC-02 | F-01 | U | "  test LENDER  " | `LISTED` (case/space-insensitive) | P0 |
| TC-03 | F-01 | U | "Tst Lendr" | `POSSIBLE_MATCH`, "Test Lender" in suggestions (≤ 3) | P0 |
| TC-04 | F-01 | U | "Quick Paisa Now" | `NOT_LISTED`, no crash | P0 |
| TC-05 | F-01 | A | `q=` blank / whitespace | 400 `EMPTY_QUERY` | P0 |
| TC-06 | F-01 | U | Urdu alias "ڈیمو کیش" | `LISTED` (Demo Cash) | P1 |
| TC-07 | F-02 | U | `https://play.google.com/store/apps/details?id=pk.test.lender&hl=en&gl=PK` | package `pk.test.lender`, `LISTED` | P0 |
| TC-08 | F-02 | U | Bare `pk.test.lender` | `query_type=package`, `LISTED` | P0 |
| TC-09 | F-02 | U | `https://example.com/app` and malformed Play URL | Treated as name query or `NOT_LISTED`; no exception | P1 |
| TC-10 | F-08 | A | `GET /api/whitelist/meta` | `as_of`, `source_url`, `count` present | P0 |

### 5.2 APK intake and parsing

| ID | Feature | Type | Input / steps | Expected | P |
|---|---|---|---|---|---|
| TC-11 | F-03 | M | DEMO-GREEN | AppInfo has package, label, versions, permissions, cert | P0 |
| TC-12 | F-03 | A | `not_apk.apk` | 415 `NOT_AN_APK` | P0 |
| TC-13 | F-03 | A | `empty.apk` | 415 `NOT_AN_APK` | P0 |
| TC-14 | F-03 | A | `oversized` stream | 413 `FILE_TOO_LARGE`, upload aborted early | P0 |
| TC-15 | F-03 | A | `no_manifest.apk` | 422 `UNREADABLE_APK` | P0 |
| TC-16 | F-03 | A | `many_entries.apk` | 422 `SUSPICIOUS_ARCHIVE` | P1 |
| TC-17 | F-03 | A | `bomb.apk` | 422 `SUSPICIOUS_ARCHIVE`, nothing decompressed | P1 |
| TC-18 | F-07 | A | Run TC-12…TC-17 and one success | Temp upload dir is empty afterwards | P0 |
| TC-19 | F-03 | A | Request with no file | 400 `NO_FILE` | P1 |
| TC-20 | F-03 | M | 5 real APKs of different sizes | All parse or fail with a friendly code; none hang > 30 s | P0 |

### 5.3 Rules engine

| ID | Feature | Type | Input / steps | Expected | P |
|---|---|---|---|---|---|
| TC-21 | F-04 | U | Each `restricted` permission alone | One `restricted` finding, `source=secp` | P0 |
| TC-22 | F-04 | U | Each `high` permission alone | One `high` finding | P0 |
| TC-23 | F-04 | U | Each `explain` permission alone | One `explain` finding | P1 |
| TC-24 | F-04 | U | READ_CONTACTS + SEND_SMS | Capability `text_your_contacts` with `triggered_by` | P0 |
| TC-25 | F-04 | U | READ_CONTACTS only | No `text_your_contacts` (needs all) | P0 |
| TC-26 | F-04 | U | READ_MEDIA_IMAGES + INTERNET | Capability `upload_photos` (requires_any path) | P1 |
| TC-27 | F-04 | U | `perms_edge.json` | De-duplicated; short/full forms normalised; custom perm in `other_permissions` | P0 |
| TC-28 | F-04 | U | Load rules YAML | Validates; every rule has all 4 text fields; invalid YAML fails loudly | P0 |

### 5.4 Verdict (decision table SPEC §3.3)

| ID | Feature | Type | Input / steps | Expected | P |
|---|---|---|---|---|---|
| TC-29 | F-05 | U | Listed package + `perms_clean` | GREEN, `LISTED_CLEAN`, score 0–29 | P0 |
| TC-30 | F-05 | U | Listed package + `perms_contacts` | ORANGE, `LISTED_RISKY`, score 30–69 | P0 |
| TC-31 | F-05 | U | Unlisted package + `perms_harasser` | RED, `NOT_LISTED`, score 70–100 | P0 |
| TC-32 | F-05 | U | Unlisted package + no permissions | RED, `NOT_LISTED`, score ≥ 70 | P0 |
| TC-33 | F-09 | U | Unlisted package, label "Test Lendr" | RED, `IMPERSONATION`, `similar_to` = Test Lender, score ≥ 85 | P0 |
| TC-34 | F-15 | U | `pk.test.lender` with different cert | RED, `NOT_OFFICIAL_BUILD` | P1 |
| TC-35 | F-15 | U | `pk.demo.cash` unsigned | RED, `NOT_OFFICIAL_BUILD` | P1 |
| TC-36 | F-15 | U | `pk.demo.cash` signed, no cert on file | Not RED for cert reasons (check skipped) | P1 |
| TC-37 | F-05 | U | Property test: random permission sets | Score always within the band of its level | P1 |
| TC-38 | F-05 | U | Scan every string in rules YAML, i18n JSON, explain.py | None contains forbidden words (SPEC §3.3) | P0 |
| TC-39 | F-06 | U | Every finding, capability, verdict, error, i18n key | Has non-empty EN **and** UR text; en.json and ur.json have identical keys | P0 |
| TC-40 | F-05 | U | Same input twice | Identical report (except timestamps/duration) | P1 |

### 5.5 API

| ID | Feature | Type | Input / steps | Expected | P |
|---|---|---|---|---|---|
| TC-41 | — | A | `GET /api/health` | 200, versions present | P0 |
| TC-42 | — | A | Force an internal exception | 500 `INTERNAL`, generic message, no traceback in body | P0 |
| TC-43 | — | A | Any response | CSP, nosniff, Referrer-Policy, Permissions-Policy headers present | P0 |
| TC-44 | F-05 | A | `POST /api/scan` success (parser mocked with `appinfo_*.json`) | Body validates against `ScanReport` model | P0 |
| TC-45 | — | A | Every error code | Same `{error:{code,message_en,message_ur}}` shape | P0 |

### 5.6 Web UI / UX

| ID | Feature | Type | Input / steps | Expected | P |
|---|---|---|---|---|---|
| TC-46 | F-01 | E | Type approved name → Check | Lookup result card with status + list date | P0 |
| TC-47 | F-10 | E | Tap "Try a sample" | Full report renders with "Sample" badge, works offline | P0 |
| TC-48 | F-06 | E | Toggle اردو | `lang=ur`, `dir=rtl`, Nastaliq font, all visible text Urdu; choice persists on reload | P0 |
| TC-49 | F-06 | M | Urdu report on 360 px phone | No overlapping/clipped text; numbers and package names render LTR | P0 |
| TC-50 | — | M | Scan with slow network (DevTools throttling) | Step list shown; button disabled; no double submit | P1 |
| TC-51 | — | M | Stop server, then check an app | "Can't reach the checker" + retry + sample link | P0 |
| TC-52 | — | A/M | APK whose label is `<img src=x onerror=alert(1)>` (fixture AppInfo via mocked parser) | Label shown as plain text; no script runs | P0 |
| TC-53 | F-11 | M | Share on WhatsApp | Opens wa.me with app label + verdict + date only | P1 |
| TC-54 | F-14 | M | Open Technical details | Package, versions, SHA-256, cert, raw permissions with tiers | P1 |
| TC-55 | — | M | 360 px width, all screens | No horizontal scroll; tap targets ≥ 44 px | P0 |
| TC-56 | — | M | Keyboard only (Tab/Enter/Space) | Can run lookup, choose file, open details, switch language | P1 |
| TC-57 | — | M | Screen reader (TalkBack or NVDA) | Verdict announced when result appears | P2 |
| TC-58 | F-13 | M | Android Chrome → Add to Home Screen | Installs with correct name/icon; opens standalone | P1 |
| TC-59 | — | M | Lighthouse (mobile) | Accessibility ≥ 90, Best Practices ≥ 90, no console errors | P1 |

### 5.7 CLI

| ID | Feature | Type | Input / steps | Expected | P |
|---|---|---|---|---|---|
| TC-60 | F-12 | U | `qarzxray lookup "Test Lender" --json` | Valid JSON `LookupReport`, exit code 0 | P1 |
| TC-61 | F-12 | U | `qarzxray scan not_apk.apk` | Friendly error, exit code 3 | P1 |
| TC-62 | F-12 | U | `scan-dir` with 2 fixtures + 1 bad file → CSV | 3 rows; bad file row has error code; no crash | P1 |
| TC-63 | F-12 | M | `qarzxray serve` | UI reachable at 127.0.0.1:8000 | P0 |

### 5.8 Non-functional and release

| ID | Area | Type | Input / steps | Expected | P |
|---|---|---|---|---|---|
| TC-64 | NFR-01 | M | Name lookup timing | < 300 ms | P1 |
| TC-65 | NFR-01 | M | 50 MB APK scan timing | ≤ 5 s | P1 |
| TC-66 | NFR-02 | M | Wi-Fi off: open app, sample, lookup, local scan | All work | P0 |
| TC-67 | NFR-06 | M | Fresh clone in a new folder, follow README only | Running in ≤ 5 min | P0 |
| TC-68 | NFR-08 | A | CI gitleaks job | Passes; no secrets | P0 |
| TC-69 | NFR-06 | M | `docker build` + `docker run -p 8000:8000` | UI reachable | P1 |
| TC-70 | Rulebook | M | Repo check: public, LICENSE, README sections, acknowledgements | All present (§9 checklist) | P0 |

---

## 6. Traceability

| Feature | Test cases |
|---|---|
| F-01 Name lookup | TC-01–06, TC-46 |
| F-02 Play link / package | TC-07–09 |
| F-03 APK scan | TC-11–17, TC-19–20 |
| F-04 Rules engine | TC-21–28 |
| F-05 Verdict | TC-29–32, TC-37–38, TC-40, TC-44 |
| F-06 Bilingual / RTL | TC-39, TC-48–49 |
| F-07 Privacy | TC-18 |
| F-08 Transparency | TC-10, TC-46 |
| F-09 Impersonation | TC-33 |
| F-10 Sample reports | TC-47 |
| F-11 WhatsApp share | TC-53 |
| F-12 CLI | TC-60–63 |
| F-13 Installable | TC-58 |
| F-14 Technical details | TC-54 |
| F-15 Official build | TC-34–36 |
| Security | TC-12–18, TC-42–43, TC-52, TC-68 |

---

## 7. Quality gates (definition of done)

A phase is done only when all of these hold:

- [ ] `ruff check .` clean, `ruff format --check .` clean
- [ ] `pytest` green; coverage on `qarzxray/` ≥ 80%
- [ ] All P0 tests for the phase's features pass
- [ ] No open S1 or S2 defects
- [ ] No secrets, no APKs, no local tool files staged (`git status` reviewed before commit)
- [ ] New UI strings exist in both `en.json` and `ur.json`

---

## 8. Defects

| Severity | Meaning | Rule |
|---|---|---|
| S1 — Blocker | Wrong verdict, crash, data kept after scan, script injection | Fix immediately; stop feature work |
| S2 — Major | A Must feature broken or unusable in Urdu/mobile | Fix before next phase |
| S3 — Minor | Cosmetic or wording issue | Fix in Phase 4/5 if time |
| S4 — Trivial | Nice-to-have polish | Backlog / GitHub issue |

Log defects as GitHub issues with the bug-report template (steps, expected, actual, screenshot). This also shows active maintenance in the repo.

---

## 9. Pre-submission and demo-day checklist

**Rulebook (eligibility)**
- [ ] Repository is public and opens without login
- [ ] `LICENSE` (MIT) present at root
- [ ] README: name, problem, solution, features, tech stack, architecture, setup, demo, team contributions, licence, acknowledgements
- [ ] Third-party libraries, fonts, icons, data sources and AI tools acknowledged
- [ ] gitleaks clean; no keys, no `.env`, no APKs in history
- [ ] Meaningful commit history across both days

**Demo**
- [ ] Laptop charged; charger packed
- [ ] `qarzxray serve` tested with Wi-Fi off
- [ ] `demo-apks/` has DEMO-GREEN, DEMO-RED, DEMO-IMPOSTOR (and DEMO-REPACK if F-15 is built)
- [ ] Browser zoom set so the verdict card is readable on the projector
- [ ] "Try a sample" works (fallback if uploads fail)
- [ ] Backup demo video (≤ 3 min) saved locally and in the README
- [ ] Phone tested over the same network (optional live phone demo)
- [ ] Submission form completed on 15 Dec before the event
- [ ] 3-minute script rehearsed twice with a timer (SPEC §11)

---

## 10. Test summary (fill in before submission)

| Metric | Value |
|---|---|
| Automated tests | ___ passed / ___ total |
| Coverage (`qarzxray/`) | ___ % |
| P0 manual tests | ___ / ___ passed |
| Real APKs tested | ___ |
| Open defects | S1 ___ · S2 ___ · S3 ___ |
| Lighthouse (mobile) | Accessibility ___ · Best Practices ___ |

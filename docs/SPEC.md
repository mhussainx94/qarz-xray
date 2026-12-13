# Qarz X-Ray — Product & Technical Specification

**Version:** 1.0 · 13 December 2026
**Author:** Muhammad Hussain
**Event:** AWS × IEEE HACKDAY, NUTECH — demo 15 December 2026
**Status:** Source of truth. Claude Code reads this before every build phase. Section numbers (§) are referenced in prompts and in `docs/TEST_PLAN.md`.

---

## 1. Product

### 1.1 One-liner

Qarz X-Ray tells you — in Urdu or English — whether a loan app is approved by SECP and what it could do with your phone, **before you install it**.

Tagline: *"Check a loan app before it checks you."* / *"قرض ایپ انسٹال کرنے سے پہلے اس کا ایکسرے کریں۔"*

### 1.2 Problem

- Illegal digital lending apps harass borrowers by reading their contact list and messaging family and friends.
- SECP publishes an official whitelist of approved digital lending apps and states that unlisted lending apps are unauthorised. SECP rules also restrict approved apps from accessing a borrower's contacts and photo gallery.
- **The gap:** the whitelist is a PDF that ordinary borrowers never open, Android permission screens are technical jargon, and nothing connects "this app asks for X" to "this app can do Y to you". Fake apps also copy the names of approved apps.

### 1.3 Users

| Persona | Situation | What they need |
|---|---|---|
| **P1 — Borrower** | Got a loan app link or APK on WhatsApp/Facebook; needs money fast | A 5-second yes/no in plain Urdu, on a phone |
| **P2 — Helper** | Family member, NGO worker, bank or university staff checking for someone else | A shareable, trustworthy result with the source and date |
| **P3 — Researcher / developer** | Journalist, security researcher, regulator, student | Batch scanning, JSON/CSV output, open rules and data they can reuse |

### 1.4 What makes it different (the innovation)

1. **Two-source verdict.** Legal status (SECP whitelist) and technical behaviour (APK permissions) combined into one answer. Neither source alone is enough.
2. **Capabilities, not permissions.** Permission *combinations* are translated into real-world harms: `READ_CONTACTS + SEND_SMS` becomes "Can send messages to everyone in your phonebook."
3. **Impersonation detection.** Catches apps that copy an approved app's name but have a different package ID, or reuse the official package ID without the official signing certificate.
4. **Urdu-first, plain language.** Full Urdu (RTL, Nastaliq) and English. No jargon on the main screen; technical details are one tap away.
5. **Private by design.** No accounts, no database, no analytics. Uploaded files are deleted immediately. Works fully offline.
6. **Honest and transparent.** Never says "scam". Every result shows the rule source and the date of the SECP list it used.
7. **Open data and tooling.** The whitelist JSON and the rules YAML are reusable open datasets; a CLI supports batch scanning for researchers.

### 1.5 Working order (the user flow — this is the pitch)

1. **Quick check:** type the loan app's name or paste its Play Store link.
2. **Whitelist check:** Qarz X-Ray looks it up on SECP's official whitelist and answers instantly (approved / did you mean / not found).
3. **Deep check:** upload the APK file. Qarz X-Ray reads its permission list **without installing or running it**.
4. **Rules check:** each permission is compared against SECP's restrictions and a risk model, including dangerous combinations and impersonation checks.
5. **Verdict:** a red, orange or green card with the reasons and what to do next, in Urdu or English — shareable on WhatsApp.

### 1.6 Scope (MoSCoW)

Feature IDs are used for traceability in `TEST_PLAN.md`.

**Must**

| ID | Feature |
|---|---|
| F-01 | Lookup by app name — fuzzy matching with "did you mean" suggestions, aliases (incl. Urdu names) |
| F-02 | Lookup by Play Store link or bare package ID — exact match |
| F-03 | APK upload and static scan (manifest only; never installs or runs code) |
| F-04 | Rules engine — permission tiers + capabilities (combinations) |
| F-05 | Verdict — RED / ORANGE / GREEN, reason code, 0–100 risk score, bilingual summary and advice |
| F-06 | Bilingual UI (English / Urdu) with correct RTL layout |
| F-07 | Privacy — upload deleted after every scan; nothing stored; no cookies or analytics |
| F-08 | Transparency — every result shows the SECP list date and rule sources |
| F-09 | Impersonation check — name resembles an approved app but package differs |

**Should**

| ID | Feature |
|---|---|
| F-10 | "Try a sample" — pre-built sample reports (demo-safe, works offline) |
| F-11 | Share verdict on WhatsApp (app name + verdict only) |
| F-12 | CLI — `lookup`, `scan`, `scan-dir` (CSV/JSON), `serve`, `whitelist-info` |
| F-13 | Installable on phones (web manifest, icons, minimal service worker) |
| F-14 | Technical details panel — package, version, SDKs, SHA-256, certificate, raw permissions |
| F-15 | Official-build check — if the whitelist entry has a signing-certificate fingerprint, the APK's certificate must match; unsigned APKs claiming an approved package are flagged |

**Could** (only after all Must + Should are done and tested)

| ID | Feature |
|---|---|
| F-16 | "Listen" — read the verdict aloud using the browser's speech engine when an Urdu/English voice is available |
| F-17 | Extract URLs/domains embedded in the APK |
| F-18 | Simple per-IP rate limit for public deployment |

**Won't (this version):** native Android app, scanning apps already installed on a phone, user accounts, database, LLM/AI calls, live Play Store scraping. These go on the roadmap slide.

---

## 2. Architecture

### 2.1 Principles

- **Core is a pure library.** All decisions live in `qarzxray/` and have no web or CLI knowledge. The API and CLI are thin adapters over one entry point: `scanner.py`.
- **Rules and data are files, not code.** `data/permission_rules.yaml` and `data/secp_whitelist.json` are versioned, reviewable, and reusable by others.
- **Deterministic and explainable.** Same input → same verdict, every time. Every finding points to a rule and a source.
- **Static analysis only.** The APK is treated as untrusted data: parsed, never installed, executed or decompiled.
- **Offline and stateless.** No outbound network calls, no database, no stored uploads.

### 2.2 System context

```mermaid
flowchart LR
  subgraph Clients
    W[Web UI / PWA<br/>phone or laptop]
    C[CLI<br/>qarzxray]
  end
  subgraph Server["FastAPI server (api/)"]
    A[Routes + upload guard<br/>+ security headers]
  end
  subgraph Core["Core library (qarzxray/)"]
    S[scanner.py<br/>orchestrator]
    P[apk_parser.py<br/>static manifest read]
    L[whitelist.py<br/>exact + fuzzy + impersonation]
    R[rules.py<br/>tiers + capabilities]
    V[verdict.py<br/>decision table + score]
    E[explain.py<br/>EN / UR text]
  end
  D[(data/secp_whitelist.json)]
  Y[(data/permission_rules.yaml)]
  W -->|HTTP JSON| A
  A --> S
  C --> S
  S --> P
  S --> L
  S --> R
  S --> V
  V --> E
  D --> L
  Y --> R
```

### 2.3 Components

| Component | Responsibility | Depends on |
|---|---|---|
| `qarzxray/models.py` | Pydantic models (§3.4) | — |
| `qarzxray/apk_parser.py` | Validate file, read manifest: package, label, versions, permissions, signing certificates | androguard (`APK` class only) |
| `qarzxray/whitelist.py` | Load whitelist; Play-URL → package; exact package lookup; fuzzy name lookup; impersonation check | rapidfuzz |
| `qarzxray/rules.py` | Load rules YAML; normalise permission names; produce findings and capabilities | PyYAML |
| `qarzxray/verdict.py` | Apply decision table (§3.3); compute risk score | — |
| `qarzxray/explain.py` | Bilingual verdict titles, summaries, advice | rules/i18n text |
| `qarzxray/scanner.py` | `scan_apk(path) -> ScanReport`, `lookup(query) -> LookupReport` | all of the above |
| `qarzxray/cli.py` | Typer CLI (§5) | scanner |
| `api/main.py` | App factory, routes (§4), static file serving, security headers, upload guard | FastAPI, scanner |
| `web/` | Vanilla HTML/CSS/JS client, i18n, PWA files (§6) | API |

### 2.4 APK scan sequence

```mermaid
sequenceDiagram
  actor U as User
  participant W as Web UI
  participant A as API
  participant S as Scanner
  participant P as APK parser
  participant L as Whitelist
  participant R as Rules engine
  participant V as Verdict
  U->>W: Choose APK file
  W->>A: POST /api/scan (multipart)
  A->>A: Stream to temp file, enforce 100 MB cap
  A->>A: Check ZIP magic + archive limits
  A->>S: scan_apk(temp_path)
  S->>P: parse_apk()
  P-->>S: AppInfo (package, label, permissions, certs)
  S->>L: match(package, label, certs)
  L-->>S: WhitelistMatch
  S->>R: evaluate(permissions)
  R-->>S: findings + capabilities
  S->>V: decide(match, findings, capabilities)
  V-->>S: Verdict (level, reason, score, texts)
  S-->>A: ScanReport
  A->>A: Delete temp file (always, in finally)
  A-->>W: 200 ScanReport JSON
  W-->>U: Verdict card (EN / UR)
```

### 2.5 Architecture decisions (ADRs)

| # | Decision | Why | Trade-off |
|---|---|---|---|
| ADR-1 | Rule-based engine, no LLM | Deterministic, explainable, offline, no API keys to leak | Less flexible wording — solved with curated bilingual text |
| ADR-2 | Mobile-first web app (installable), not native Android | 2-day build, judges open a link, engine is Python | Can't scan already-installed apps — roadmap item |
| ADR-3 | Manifest-only static parsing (`androguard` `APK` class, not `AnalyzeAPK`) | Fast (<5 s), safe, enough for permissions + certs | No code-level behaviour analysis |
| ADR-4 | Rules + whitelist as versioned data files | Reviewable, reusable open data, no redeploy for rule changes | Must validate files on load |
| ADR-5 | Stateless, no database | Privacy by design, zero ops | No history or analytics — intentional |
| ADR-6 | Vanilla JS + CSS, no build step, self-hosted fonts/icons | Nothing to break on demo day, works offline | More manual DOM code — kept small with `render.js` helpers |
| ADR-7 | Package-ID matching for APKs, never name-only | Names are easy to copy; name similarity is used only to *detect* impersonation | Whitelist entries need package IDs (manual curation) |

### 2.6 Non-functional requirements

| ID | Requirement | Target |
|---|---|---|
| NFR-01 | Performance | Name lookup < 300 ms; 50 MB APK scan ≤ 5 s on a laptop |
| NFR-02 | Offline | Full functionality with no internet (no CDNs, no external calls) |
| NFR-03 | Privacy | No upload persisted; no cookies, accounts or analytics |
| NFR-04 | Reliability | Any malformed input returns a friendly bilingual error, never a stack trace |
| NFR-05 | Accessibility | WCAG 2.1 AA contrast; Lighthouse Accessibility ≥ 90 (mobile) |
| NFR-06 | Portability | Runs via `pip install -e .` + `qarzxray serve`, or `docker run` |
| NFR-07 | Maintainability | Core test coverage ≥ 80%; `ruff` clean; data files validated on load |
| NFR-08 | Security | No secrets in repo (gitleaks in CI); security headers on every response |

---

## 3. Data

### 3.1 `data/secp_whitelist.json`

```json
{
  "meta": {
    "source": "SECP — White List of Digital Lending Apps",
    "source_url": "https://www.secp.gov.pk/document/digital-lending-apps-being-run-and-administered-by-duly-licensed-lending-nbfcs/",
    "as_of": "2026-09-11",
    "pdf_filename": "Name-of-Digital-Applications-run-by-the-Lending-NBFC-September-29-2026.pdf",
    "retrieved_on": "2026-12-13",
    "curated_by": "Muhammad Hussain",
    "notes": "Package IDs taken from the official Play Store links listed by SECP."
  },
  "entries": [
    {
      "nbfc": "Example NBFC Ltd",
      "app_name": "Example App",
      "aliases": ["ایگزیمپل"],
      "category": "nano",
      "play_store_url": "https://play.google.com/store/apps/details?id=pk.example.app",
      "package_id": "pk.example.app",
      "signing_cert_sha256": null
    }
  ]
}
```

- `category`: `nano` | `other` (EWA, BNPL, B2B, B2C …).
- `aliases`: optional alternative spellings and Urdu names.
- `signing_cert_sha256`: optional list of SHA-256 fingerprints (uppercase hex, colon-free). Filled only for apps where the official APK was obtained from your own phone (F-15).
- The example entry above is illustrative only — the shipped file contains only real entries copied from SECP's PDF.
- The loader validates the file with Pydantic and fails loudly on bad data.

### 3.2 `data/permission_rules.yaml`

```yaml
version: "2026.12.13"

sources:
  secp:
    name: "SECP digital lending rules (contacts and photo gallery restriction)"
    url: "https://www.secp.gov.pk/media-center/press-releases/secp-publishes-digital-lending-applications-whitelist/"
  model:
    name: "Qarz X-Ray risk model"
    url: "docs/SPEC.md#32-datapermission_rulesyaml"

permissions:
  - id: READ_CONTACTS                       # short form, used as key
    permission: android.permission.READ_CONTACTS
    tier: restricted                        # restricted | high | explain
    category: contacts
    icon: users
    title_en: "Reads your contact list"
    title_ur: "آپ کے رابطوں کی فہرست پڑھتی ہے"   # TODO review Urdu
    why_en: "Illegal lenders use contact lists to pressure borrowers through family and friends."
    why_ur: "غیر قانونی قرض ایپس رابطوں کی فہرست سے رشتہ داروں اور دوستوں کے ذریعے دباؤ ڈالتی ہیں۔"   # TODO review Urdu
    source: secp

capabilities:
  - id: text_your_contacts
    requires_all: [READ_CONTACTS, SEND_SMS]
    severity: high
    icon: message-alert
    title_en: "Can send messages to everyone in your phonebook"
    title_ur: "آپ کی فون بک کے ہر فرد کو پیغام بھیج سکتی ہے"   # TODO review Urdu
    why_en: "..."
    why_ur: "..."
    source: model
```

**Tiers**

| Tier | Permissions (short form) | Source |
|---|---|---|
| `restricted` | READ_CONTACTS, WRITE_CONTACTS, READ_EXTERNAL_STORAGE, READ_MEDIA_IMAGES, READ_MEDIA_VIDEO, MANAGE_EXTERNAL_STORAGE | secp |
| `high` | READ_SMS, RECEIVE_SMS, SEND_SMS, READ_CALL_LOG, WRITE_CALL_LOG, CALL_PHONE, RECORD_AUDIO, GET_ACCOUNTS, SYSTEM_ALERT_WINDOW, QUERY_ALL_PACKAGES, REQUEST_INSTALL_PACKAGES | model |
| `explain` | CAMERA, ACCESS_FINE_LOCATION, ACCESS_COARSE_LOCATION, READ_PHONE_STATE | model |

Permissions not in the file are listed under "Other permissions" in technical details and do not affect the verdict.

**Capabilities**

| id | requires_all | Meaning (EN) |
|---|---|---|
| `text_your_contacts` | READ_CONTACTS, SEND_SMS | Can send messages to everyone in your phonebook |
| `upload_contacts` | READ_CONTACTS, INTERNET | Can upload your whole contact list |
| `read_bank_sms` | READ_SMS, INTERNET | Can read your bank and OTP messages and send them out |
| `upload_photos` | (READ_EXTERNAL_STORAGE or READ_MEDIA_IMAGES or MANAGE_EXTERNAL_STORAGE), INTERNET | Can upload your photos |
| `call_your_contacts` | READ_CONTACTS, CALL_PHONE | Can call people in your phonebook |
| `screen_overlay` | SYSTEM_ALERT_WINDOW | Can show screens on top of your other apps (cover screens, pressure pop-ups) |

`upload_photos` uses `requires_any` + `requires_all`: `requires_any: [READ_EXTERNAL_STORAGE, READ_MEDIA_IMAGES, MANAGE_EXTERNAL_STORAGE]`, `requires_all: [INTERNET]`.

**Normalisation:** accept both `android.permission.X` and `X`; de-duplicate; ignore case of the short form; unknown/custom permissions are kept as "other".

### 3.3 Verdict decision table

Evaluated top to bottom; the first matching row wins.

| # | Condition | Level | Reason code |
|---|---|---|---|
| 1 | Package matches a whitelist entry **and** entry has `signing_cert_sha256` **and** APK certificate does not match | RED | `NOT_OFFICIAL_BUILD` |
| 2 | Package matches a whitelist entry **and** the APK is unsigned | RED | `NOT_OFFICIAL_BUILD` |
| 3 | Package does **not** match **and** app label is similar (score ≥ 88) to an approved app name or alias | RED | `IMPERSONATION` |
| 4 | Package does **not** match | RED | `NOT_LISTED` |
| 5 | Package matches **and** any `restricted` or `high` finding, or any capability | ORANGE | `LISTED_RISKY` |
| 6 | Package matches, only `explain` findings or none | GREEN | `LISTED_CLEAN` |

**Risk score (0–100)** — banded so the meter always agrees with the colour:

```
R = restricted findings, H = high findings, C = capabilities, E = explain findings
GREEN : score = min(29, 5·E)
ORANGE: score = min(69, 30 + 8·R + 4·H + 6·C)
RED   : score = min(100, 70 + 6·R + 3·H + 4·C)   (IMPERSONATION / NOT_OFFICIAL_BUILD: min 85)
```

**Name / link lookup** (no APK) returns a whitelist status, not a full verdict:

| Status | Rule | UI colour |
|---|---|---|
| `LISTED` | Exact package match, or name/alias score ≥ 90 | Green |
| `POSSIBLE_MATCH` | Best name score 70–89 → show up to 3 suggestions | Neutral/amber |
| `NOT_LISTED` | Best score < 70, or package not found | Red |

All thresholds live as named constants in one module (`qarzxray/config.py`).

**Wording rule:** no user-facing string may contain "scam", "fraud", "fake", "دھوکہ" or "فراڈ". Use factual phrasing ("Not found on SECP's approved list", "Not the official app"). Enforced by an automated test.

### 3.4 Domain models (Pydantic v2)

- `AppInfo`: package, label, version_name, version_code, min_sdk, target_sdk, permissions[], sha256, signed (bool), cert_sha256[]
- `Finding`: id, permission, tier, category, icon, title_en, title_ur, why_en, why_ur, source
- `Capability`: id, severity, icon, title_en, title_ur, why_en, why_ur, source, triggered_by[]
- `WhitelistEntry`: nbfc, app_name, aliases[], category, play_store_url, package_id, signing_cert_sha256[] | None
- `WhitelistMatch`: status (`LISTED` | `POSSIBLE_MATCH` | `NOT_LISTED`), entry, score, similar_to (entry, for impersonation), suggestions[]
- `Verdict`: level, reason, score, title_en, title_ur, summary_en, summary_ur, advice_en[], advice_ur[]
- `ScanReport`: schema_version, kind=`apk_scan`, app, whitelist, findings[], capabilities[], other_permissions[], verdict, meta
- `LookupReport`: schema_version, kind=`lookup`, query, query_type (`name` | `play_url` | `package`), whitelist, status_text_en, status_text_ur, meta
- `ReportMeta`: engine_version, rules_version, whitelist_as_of, duration_ms, generated_at

---

## 4. API contract

Base path `/api`. JSON only. Same origin as the web UI (no CORS needed).

| Method | Path | Purpose | Success |
|---|---|---|---|
| GET | `/api/health` | Liveness + versions | `{"status":"ok","engine_version","rules_version","whitelist_as_of"}` |
| GET | `/api/whitelist/meta` | List source, dates, entry count | `{source, source_url, as_of, pdf_filename, retrieved_on, count}` |
| GET | `/api/lookup?q=` | Name, Play link or package lookup | `LookupReport` |
| POST | `/api/scan` | Multipart field `file` (APK) | `ScanReport` |

**Example `ScanReport` (abridged)**

```json
{
  "schema_version": "1.0",
  "kind": "apk_scan",
  "app": {"package": "pk.demo.fastqarz", "label": "FastQarz Demo", "version_name": "1.2",
          "min_sdk": 24, "target_sdk": 34, "sha256": "…", "signed": true, "cert_sha256": ["…"]},
  "whitelist": {"status": "NOT_LISTED", "entry": null, "similar_to": null, "suggestions": []},
  "findings": [{"id": "READ_CONTACTS", "tier": "restricted", "icon": "users",
                "title_en": "Reads your contact list", "title_ur": "…", "source": "secp"}],
  "capabilities": [{"id": "text_your_contacts", "severity": "high", "triggered_by": ["READ_CONTACTS","SEND_SMS"]}],
  "other_permissions": ["android.permission.INTERNET"],
  "verdict": {"level": "RED", "reason": "NOT_LISTED", "score": 91,
              "title_en": "Not found on SECP's approved list", "title_ur": "…",
              "advice_en": ["Don't install this app.", "…"], "advice_ur": ["…"]},
  "meta": {"engine_version": "1.0.0", "rules_version": "2026.12.13",
           "whitelist_as_of": "2026-09-11", "duration_ms": 1240}
}
```

**Errors** — one shape everywhere, never a stack trace:

```json
{"error": {"code": "NOT_AN_APK", "message_en": "This file is not an APK.", "message_ur": "یہ فائل APK نہیں ہے۔"}}
```

| HTTP | Code | When |
|---|---|---|
| 400 | `EMPTY_QUERY` | `q` missing or blank |
| 400 | `NO_FILE` | No file in request |
| 413 | `FILE_TOO_LARGE` | > 100 MB (checked while streaming) |
| 415 | `NOT_AN_APK` | Missing ZIP magic bytes, empty file |
| 422 | `SUSPICIOUS_ARCHIVE` | > 20,000 entries or > 1 GB total uncompressed size |
| 422 | `UNREADABLE_APK` | No/invalid `AndroidManifest.xml`, androguard failure |
| 429 | `RATE_LIMITED` | All scan slots busy (`config.MAX_CONCURRENT_SCANS`); per-IP limit only if F-18 is built |
| 500 | `INTERNAL` | Anything else (logged server-side, generic message to client) |

**Security headers** on every response: `Content-Security-Policy: default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`.

---

## 5. CLI

```
qarzxray lookup "<name | play url | package>" [--json] [--lang en|ur]
qarzxray scan <file.apk> [--json] [--lang en|ur]
qarzxray scan-dir <folder> --out report.csv|report.json
qarzxray whitelist-info
qarzxray serve [--host 127.0.0.1] [--port 8000]
```

- Human output: coloured verdict line, findings, capabilities, advice (uses `rich` if available, plain text otherwise).
- Exit codes: `0` GREEN / LISTED, `1` ORANGE / POSSIBLE_MATCH, `2` RED / NOT_LISTED, `3` input error — so the tool can be used in scripts and CI.
- `scan-dir` never stops on one bad file; it records the error code in that row.

---

## 6. UI / UX specification

### 6.1 Principles

1. **Answer first.** The verdict colour, icon and one sentence are visible without scrolling.
2. **Plain language.** No permission names on the main view — only capabilities and plain findings. Jargon lives in "Technical details".
3. **Trust signals.** Every result shows "Official SECP list · as of {date}" and the privacy promise.
4. **Never colour alone.** Each verdict has colour + icon + text label.
5. **Urdu is a first-class language,** not a translation afterthought: RTL layout, Nastaliq font, larger size.
6. **Calm, not scary.** Factual wording, clear next steps. No alarm sounds, no flashing.

### 6.2 Screen map

```
Home ──(name / link)──► Lookup result ──(Scan APK)──► Scanning ──► Report
  │                                                        │
  ├──(Scan APK)────────────────────────────────────────────┘
  ├──(Try a sample)──► Report (sample badge)
  └──(How it works)──► About & sources
Any step ──► Error state (friendly, bilingual, with retry)
```

Routing: hash routes (`#/`, `#/result`, `#/about`) handled in `app.js`; browser Back works.

### 6.3 Screens

**Home** (mobile, 360 px)

```
┌──────────────────────────────────┐
│ ◉ Qarz X-Ray           [اردو|EN] │
├──────────────────────────────────┤
│  Check a loan app                │
│  before it checks you.           │
│ ┌──────────────────────────────┐ │
│ │ 🔍 App name or Play Store link│ │
│ └──────────────────────────────┘ │
│ [        Check app             ] │
│ ─────────────  or  ───────────── │
│ [ ⬆  Scan an APK file          ] │
│        Try a sample ›            │
│                                  │
│ ✓ Official SECP list · 11 Sep 2026│
│ 🔒 Your file is deleted right     │
│    after the scan.               │
│ How it works  ①  ②  ③           │
└──────────────────────────────────┘
```

**Lookup result** — status card (LISTED / POSSIBLE_MATCH with suggestion chips / NOT_LISTED), the NBFC name if listed, the list date, and a primary call to action: "Get a deeper check — scan the APK".

**Scanning** — three honest progress steps that tick as the request completes: "Reading the app…", "Checking SECP list…", "Checking permissions…". The submit button is disabled while scanning.

**Report**

```
┌──────────────────────────────────┐
│ ‹ Back                 [اردو|EN] │
│ ┌──────────────────────────────┐ │
│ │ ⛔  NOT APPROVED              │ │
│ │ Not found on SECP's approved │ │
│ │ list                         │ │
│ │ FastQarz Demo · v1.2         │ │
│ │ Risk ███████████░  91 / 100  │ │
│ └──────────────────────────────┘ │
│ What this app can do             │
│ ┌──────────────────────────────┐ │
│ │ 👥 Can send messages to       │ │
│ │    everyone in your phonebook │ │
│ └──────────────────────────────┘ │
│ ┌──────────────────────────────┐ │
│ │ 🖼 Can upload your photos     │ │
│ └──────────────────────────────┘ │
│ SECP status                      │
│  Not on the list (as of 11 Sep)  │
│ What you should do               │
│  1. Don't install this app.      │
│  2. Borrow only from apps on     │
│     SECP's list.                 │
│ [ Share on WhatsApp ] [ Check another ] │
│ ▸ Technical details              │
│ Sources · Disclaimer             │
└──────────────────────────────────┘
```

Order of content on the report: verdict banner → capabilities (most severe first) → remaining findings → SECP status → advice → actions → technical details (collapsed) → sources and disclaimer.

**About & sources** — what Qarz X-Ray checks, what it does not check, data sources with dates, privacy promise, open-source link, disclaimer.

### 6.4 States

| State | Behaviour |
|---|---|
| Empty | Home with input focused on desktop; examples under the box ("e.g. app name or play.google.com link") |
| Loading | Step list + spinner; inputs disabled; prevents double submit |
| Success | Report; focus moves to verdict heading; verdict announced via `aria-live="polite"` |
| Error | Bilingual message from API error code, a hint, and "Try again"; never raw error text |
| Offline (API unreachable) | "Can't reach the checker" + retry + "Try a sample" link |
| Sample | Yellow "Sample report — not a real app" badge at top |

### 6.5 Design tokens

```css
--brand-900:#0B2545;  --brand-600:#13497B;  --accent:#0E9F6E;
--red-bg:#FEF3F2;  --red-border:#FDA29B;  --red-text:#B42318;
--orange-bg:#FFFAEB; --orange-border:#FEC84B; --orange-text:#93370D;
--green-bg:#ECFDF3; --green-border:#75E0A7; --green-text:#067647;
--text:#101828; --text-muted:#475467; --border:#EAECF0;
--surface:#FFFFFF; --page:#F9FAFB;
--radius-card:12px; --radius-pill:999px;
--space-1:4px; --space-2:8px; --space-3:12px; --space-4:16px;
--space-5:24px; --space-6:32px; --space-7:48px;
--font-en: "Inter", system-ui, sans-serif;
--font-ur: "Noto Nastaliq Urdu", serif;
```

- Type scale (EN): 14 / 16 (body) / 18 / 22 / 28 (verdict title). Urdu: body 18 px, verdict title 30 px, `line-height: 2`.
- Layout: single column, `max-width: 640px`, centred; 16 px side padding on mobile.
- Elevation: one subtle shadow for cards; verdict banner uses tinted background + 2 px border.
- Motion: 150–250 ms ease-out; disabled under `prefers-reduced-motion`.
- Icons: inline SVG from Lucide (ISC licence), self-hosted. Fonts self-hosted (SIL OFL) in `web/fonts/`.

### 6.6 Bilingual and RTL rules

- **One source per text.** Result texts (verdict titles, summaries, advice, findings, capabilities, lookup status, API error messages) are produced on the server — `explain.py`, `data/permission_rules.yaml`, `api/errors.py` — and arrive in the API response in both languages. Interface text (labels, buttons, headings, steps, static copy, client-side errors such as offline/timeout) lives in `web/i18n/en.json` and `web/i18n/ur.json`. No hard-coded strings in JS or HTML.
- Switching language sets `<html lang="ur" dir="rtl">` (or `en`/`ltr`) and swaps the font family.
- Use CSS logical properties (`margin-inline-start`, `padding-inline`, `inset-inline-end`) so the layout mirrors automatically.
- Numbers, package names, SHA-256 and URLs are wrapped in `<bdi>`/`dir="ltr"` spans so they render correctly inside Urdu text.
- Default language: English for the demo, with the اردو toggle prominent. Choice remembered in `localStorage` (wrapped in try/catch).
- Every Urdu string must be reviewed by a native speaker before submission (marked `TODO review Urdu` until then).

### 6.7 Accessibility

- WCAG 2.1 AA contrast for all text, including text on orange.
- Tap targets ≥ 44 × 44 px; visible focus ring; full keyboard operation (file input via a styled `<label>`).
- Semantic HTML: one `<h1>` per view, landmarks, `<button>` for actions, `<details>` for technical details.
- Verdict region uses `role="status"` / `aria-live="polite"`.
- Images and icons have text equivalents; decorative icons have `aria-hidden="true"`.

### 6.8 Microcopy (Urdu to be reviewed)

| Key | English | Urdu |
|---|---|---|
| `app.name` | Qarz X-Ray | قرض ایکسرے |
| `home.tagline` | Check a loan app before it checks you. | قرض ایپ انسٹال کرنے سے پہلے اس کا ایکسرے کریں۔ |
| `home.placeholder` | App name or Play Store link | ایپ کا نام یا پلے اسٹور لنک |
| `home.check` | Check app | ایپ چیک کریں |
| `home.scan` | Scan an APK file | APK فائل اسکین کریں |
| `home.sample` | Try a sample | نمونہ دیکھیں |
| `trust.source` | Official SECP list · as of {date} | SECP کی سرکاری فہرست · {date} تک |
| `trust.privacy` | Your file is deleted right after the scan. Nothing is saved. | اسکین کے فوراً بعد آپ کی فائل ڈیلیٹ کر دی جاتی ہے۔ کچھ بھی محفوظ نہیں کیا جاتا۔ |
| `verdict.NOT_LISTED` | Not found on SECP's approved list | یہ ایپ SECP کی منظور شدہ فہرست میں نہیں ملی |
| `verdict.IMPERSONATION` | Looks like {app}, but it is not the official app | یہ {app} جیسی لگتی ہے، مگر یہ اصل ایپ نہیں ہے |
| `verdict.NOT_OFFICIAL_BUILD` | Uses {app}'s name, but is not the official version | یہ {app} کا نام استعمال کرتی ہے، مگر یہ اصل ورژن نہیں ہے |
| `verdict.LISTED_RISKY` | Approved, but asks for access SECP restricts | منظور شدہ ہے، مگر وہ اجازتیں مانگتی ہے جن پر SECP نے پابندی لگائی ہے |
| `verdict.LISTED_CLEAN` | Approved, and its permissions look normal | منظور شدہ ہے، اور اس کی اجازتیں عام لگتی ہیں |
| `cap.text_your_contacts` | Can send messages to everyone in your phonebook | آپ کی فون بک کے ہر فرد کو پیغام بھیج سکتی ہے |
| `cap.upload_contacts` | Can upload your whole contact list | آپ کے تمام رابطوں کی فہرست اپ لوڈ کر سکتی ہے |
| `cap.read_bank_sms` | Can read your bank and OTP messages | آپ کے بینک اور OTP والے پیغامات پڑھ سکتی ہے |
| `cap.upload_photos` | Can upload your photos | آپ کی تصاویر اپ لوڈ کر سکتی ہے |
| `advice.dont_install` | Don't install this app. | یہ ایپ انسٹال نہ کریں۔ |
| `advice.use_listed` | Borrow only from apps on SECP's list. | صرف SECP کی فہرست میں شامل ایپس سے قرض لیں۔ |
| `advice.revoke` | If it's installed, turn off contacts and photos access in Settings. | اگر انسٹال ہے تو سیٹنگز میں رابطوں اور تصاویر کی اجازت بند کر دیں۔ |
| `advice.report` | If you face harassment, report it to the authorities. | ہراسانی کی صورت میں متعلقہ اداروں کو رپورٹ کریں۔ |
| `error.NOT_AN_APK` | This file is not an APK. | یہ فائل APK نہیں ہے۔ |
| `error.FILE_TOO_LARGE` | This file is too large (max 100 MB). | یہ فائل بہت بڑی ہے (زیادہ سے زیادہ 100 MB)۔ |
| `error.UNREADABLE_APK` | We couldn't read this app file. | ہم یہ ایپ فائل نہیں پڑھ سکے۔ |
| `error.offline` | Can't reach the checker. Please try again. | چیکر سے رابطہ نہیں ہو سکا۔ دوبارہ کوشش کریں۔ |
| `action.share` | Share on WhatsApp | واٹس ایپ پر شیئر کریں |
| `action.another` | Check another app | دوسری ایپ چیک کریں |
| `report.tech` | Technical details | تکنیکی تفصیلات |
| `footer.disclaimer` | An awareness tool, not legal advice. Always confirm on SECP's website. | یہ آگاہی کا ایک ٹول ہے، قانونی مشورہ نہیں۔ ہمیشہ SECP کی ویب سائٹ پر تصدیق کریں۔ |

This table is the copy deck. `verdict.*`, `cap.*`, `advice.*` and `error.*` (except `error.offline`) are server-side texts (see §6.6); all other keys live in `web/i18n/*.json`.

`advice.report` should link to the current official complaint/cybercrime portals — **TODO: verify the official URLs before adding them.**

### 6.9 Installable app (F-13)

- `web/manifest.webmanifest`: name, short_name "Qarz X-Ray", `start_url: "/"`, `display: "standalone"`, theme `#0B2545`, icons 192 and 512 px (+ maskable).
- `web/sw.js`: cache the app shell only (HTML, CSS, JS, fonts, icons, i18n, samples) with a versioned cache name; API calls are network-only. Bump the cache version on every release.

### 6.10 Share on WhatsApp (F-11)

`https://wa.me/?text=<encoded>` with only: app label, verdict title, list date, and the project link. No file hash, no personal data.

---

## 7. Security and privacy

| Threat | Control |
|---|---|
| Malicious APK exploits the server | Never install/execute/decompile; manifest parse only; run parse in a worker thread with a 30 s timeout; at most 4 scans at once (a timed-out thread keeps its slot until it ends) |
| Huge upload / disk exhaustion | Stream to temp file, abort at 100 MB, `413` |
| Zip bomb / archive abuse | Read ZIP headers only (central directory and local headers, larger size wins): max 20,000 entries, max 1 GB declared uncompressed size, max 64 MB for each entry the parser inflates (manifest, `resources.arsc`, `META-INF/*`) |
| Path traversal via filename | Client filename is never used on disk; `tempfile.NamedTemporaryFile` in a private temp dir |
| Leftover uploads (privacy) | Delete in `finally`; startup cleans the temp dir; test asserts no files remain |
| XSS via app label / package name (attacker-controlled) | UI builds DOM with `textContent` only — never `innerHTML` with data; strict CSP |
| Error leakage | Global exception handler returns generic `INTERNAL`; details only in server logs |
| Secrets in repo | None needed; `.gitignore` + gitleaks in CI |
| False accusation / defamation | Factual wording only; forbidden-words test; sources + dates shown; disclaimer |
| Stale whitelist | "As of" date on every result; `update_whitelist.py` + documented refresh steps |
| Clickjacking | `frame-ancestors 'none'` |

---

## 8. Repository structure

```
qarz-xray/
├── qarzxray/
│   ├── __init__.py          # __version__ = "1.0.0" (single source of the version)
│   ├── config.py            # thresholds, limits, paths (QARZXRAY_HOME overrides where data/ and web/ live)
│   ├── models.py
│   ├── apk_parser.py
│   ├── whitelist.py
│   ├── rules.py
│   ├── verdict.py
│   ├── explain.py
│   ├── scanner.py           # single entry point for API and CLI
│   └── cli.py
├── api/
│   ├── __init__.py
│   ├── main.py              # create_app(), routes, static mount, headers
│   ├── uploads.py           # streaming, size cap, archive checks, cleanup
│   └── errors.py            # error codes → bilingual messages
├── web/
│   ├── index.html
│   ├── css/styles.css
│   ├── js/app.js  js/api.js  js/i18n.js  js/render.js
│   ├── i18n/en.json  i18n/ur.json
│   ├── samples/sample-red.json  sample-orange.json  sample-green.json
│   ├── fonts/  icons/
│   ├── manifest.webmanifest
│   └── sw.js
├── data/
│   ├── secp_whitelist.json
│   └── permission_rules.yaml
├── scripts/update_whitelist.py
├── tests/
│   ├── unit/  api/  e2e/
│   └── fixtures/            # permission-set JSON, fake whitelist — no real APKs
├── docs/
│   ├── SPEC.md  TEST_PLAN.md
│   └── screenshots/
├── .github/
│   ├── workflows/ci.yml     # ruff, pytest + coverage, gitleaks
│   └── ISSUE_TEMPLATE/      # bug report, new rule proposal
├── Dockerfile  .dockerignore
├── pyproject.toml
├── LICENSE                  # MIT
├── README.md
├── CONTRIBUTING.md
├── .gitattributes           # LF line endings everywhere (Windows, WSL and CI agree)
└── .gitignore               # *.apk, uploads/, .env, venv/, caches, demo-apks/
```

Local-only, never committed: `CLAUDE.md` (listed in `.git/info/exclude`) and `demo-apks/` (git-ignored).

---

## 9. Engineering standards

- Python 3.11+, type hints everywhere, `ruff` for lint + format.
- Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`), small and frequent — commit history is evidence of work.
- Stage files explicitly by path. Never commit APKs, `.env`, demo files or local AI tool files (use `.git/info/exclude` for local-only files).
- Every feature lands with tests; `ruff check . && pytest` must pass before each commit.
- No real company or app names in code, tests or sample reports (samples use clearly fictional names). Real names appear only in `data/secp_whitelist.json`, copied from SECP.
- README acknowledges third-party libraries, fonts, icons, data sources, and AI-assisted development tools used.

---

## 10. Build phases and definition of done

| Phase | When | Output | Done when |
|---|---|---|---|
| 1 — Core engine | Sun 14:00–19:00 | models, parser, whitelist, rules, verdict, explain, data files, unit tests | `pytest` green, `ruff` clean |
| 2 — Scanner, API, CLI | Sun 20:00–24:00 | `scanner.py`, decision table §3.3, impersonation, cert check, API §4, CLI §5, API tests | All endpoints match §4; error shape everywhere |
| 3 — Web UI | Mon 09:00–14:00 | All screens §6, i18n, RTL, samples, PWA | Full flow works on a phone and laptop, EN + UR |
| 4 — QA hardening | Mon 14:00–17:00 | P0/P1 tests from TEST_PLAN, security tests, E2E smoke, real APK checks | All P0 pass; no open S1/S2 bugs |
| 5 — Release | Mon 17:00–22:00 | README, screenshots, CI badge, Dockerfile, CONTRIBUTING, v1.0.0 tag, backup demo video | Fresh clone runs in ≤ 5 min; feature freeze 22:00 |
| Submit | Tue 15 Dec morning | Form submitted, demo rehearsed | Event 10:00, NUTECH |

---

## 11. Demo script (3 minutes)

| Time | Beat | What to show / say |
|---|---|---|
| 0:00–0:25 | Problem | "A loan app asks for your contacts. Miss one payment, and it messages your family. SECP keeps a list of approved apps — but it's a PDF nobody checks, and permission screens are jargon." |
| 0:25–0:45 | Idea + working order | The 5 steps of §1.5 on one slide. |
| 0:45–1:10 | Quick check | Type an approved app's name → green "Approved". Type "Fast Qarz" → red "Not found". |
| 1:10–1:50 | Proof moment | Upload the FastQarz Demo APK → RED, "Can send messages to everyone in your phonebook". Flip to Urdu. |
| 1:50–2:15 | Impersonation | Upload the look-alike APK → "Looks like {app}, but it is not the official app". |
| 2:15–2:40 | Open source | Repo, MIT licence, rules YAML anyone can extend, CLI batch scan, CI badge, tests. |
| 2:40–3:00 | Roadmap | Android app that scans installed apps in one tap; community-reviewed rules; more languages. |

Demo APKs live in a local `demo-apks/` folder (git-ignored). Never publish the look-alike APK.

---

## 12. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| androguard fails on some APKs | Scan errors in demo | Friendly `UNREADABLE_APK`; test 5 real APKs on Monday morning |
| SECP PDF hard to parse | Missing data | Manual curation (small list); script reports unparsed rows |
| Package IDs missing from PDF | Weak matching | Copy IDs from official Play links; mark `null` if unknown |
| Urdu wording mistakes | Credibility | Native review of every string on Monday |
| Live demo failure | Lost demo marks | Run on localhost offline; "Try a sample"; backup video |
| Scope creep | Unfinished core | Could items only after Must + Should pass; freeze Monday 22:00 |
| Competing deadlines | Less build time | Phases ordered so a demoable product exists after Phase 3 |

---

## 13. References

- SECP — White List of Digital Lending Apps: https://www.secp.gov.pk/document/digital-lending-apps-being-run-and-administered-by-duly-licensed-lending-nbfcs/
- SECP press release — whitelist and contacts/gallery restriction: https://www.secp.gov.pk/media-center/press-releases/secp-publishes-digital-lending-applications-whitelist/
- Android `Manifest.permission` reference: https://developer.android.com/reference/android/Manifest.permission
- androguard (Apache-2.0): https://github.com/androguard/androguard

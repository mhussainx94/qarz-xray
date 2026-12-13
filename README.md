# Qarz X-Ray

**Check a loan app before it checks you.** Qarz X-Ray tells you, in Urdu or English, whether a Pakistani loan app is on SECP's official list of approved digital lending apps and what its APK could do with your phone, before you install it.

[![CI](https://github.com/mhussainx94/qarz-xray/actions/workflows/ci.yml/badge.svg)](https://github.com/mhussainx94/qarz-xray/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)
[![Python 3.11 | 3.12](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue.svg)](pyproject.toml)

<p align="center">
  <img src="docs/screenshots/readme-home-en.png" width="240" alt="Home screen: type a loan app's name or scan its APK file">
  <img src="docs/screenshots/readme-report-en.png" width="240" alt="English report for a fictional sample app: High risk, not found on SECP's approved list, risk 100 out of 100">
  <img src="docs/screenshots/readme-report-ur.png" width="240" alt="The same report in Urdu, right-to-left, in Nastaliq script">
</p>

<p align="center"><em>Home screen, and the same sample report (a fictional app) in English and Urdu.<br>
More screenshots in <a href="docs/screenshots">docs/screenshots</a>.</em></p>

> Demo video: _link to be added before submission_

---

## Problem

- Illegal digital lending apps harass borrowers by reading their contact list and messaging their family and friends when a payment is late.
- SECP publishes an official list of approved digital lending apps and says lending apps that are not on it are not authorised. SECP rules also stop approved apps from accessing a borrower's contacts and photo gallery.
- But the list is a PDF that ordinary borrowers never open, Android permission screens are technical jargon, and nothing connects "this app asks for X" to "this app can do Y to you". Look-alike apps also copy the names of approved apps.

## Solution and how it works

Qarz X-Ray joins the legal check (SECP's list) and the technical check (what the APK asks for) into one plain answer:

1. **Quick check** — type the loan app's name or paste its Play Store link.
2. **Whitelist check** — Qarz X-Ray looks it up on SECP's official list and answers at once: approved, "did you mean…", or not found.
3. **Deep check** — upload the APK file. Qarz X-Ray reads its permission list **without installing or running it**.
4. **Rules check** — each permission is compared with SECP's restrictions and a risk model, including dangerous combinations and look-alike checks.
5. **Verdict** — a red, orange or green card with the reasons and what to do next, in Urdu or English, ready to share on WhatsApp.

## Features

- **Name, link or package lookup** with fuzzy "did you mean" suggestions and Urdu aliases.
- **Static APK scan** — reads the manifest only (androguard `APK` class); never installs, runs or decompiles code.
- **Capabilities, not jargon** — permission combinations become real-world effects, e.g. `READ_CONTACTS + SEND_SMS` → "Can send messages to everyone in your phonebook".
- **Look-alike and copied-build checks** — a label that copies an approved app's name, or an approved package ID without the official signing certificate, is flagged.
- **Red / orange / green verdict** with a 0–100 risk score that always agrees with the colour, a reason, and advice.
- **Urdu first-class** — full right-to-left layout, Nastaliq font, every text in both languages.
- **Private by design** — no accounts, cookies, analytics or database; uploads are deleted right after the scan.
- **Works offline** — fonts and icons are self-hosted; installable on a phone; sample reports work without a server.
- **Honest wording** — factual phrasing only, with the SECP list date and rule source on every result.
- **CLI for researchers** — `lookup`, `scan`, `scan-dir` (CSV / JSON), `whitelist-info`, `serve`.

## Verdict logic

For an APK, the first matching row wins ([full table](docs/SPEC.md#33-verdict-decision-table)):

| # | When | Verdict |
|---|---|---|
| 1–2 | The package ID is on SECP's list, but the APK is unsigned or not signed with the official certificate | 🔴 RED — not the official version |
| 3 | The package is not on the list, but the app name closely copies an approved app | 🔴 RED — looks like an approved app |
| 4 | The package is not on the list | 🔴 RED — not found on SECP's list |
| 5 | On the list, but asks for restricted or sensitive access | 🟠 ORANGE — be careful |
| 6 | On the list, only common permissions | 🟢 GREEN — looks okay |

Risk score bands: GREEN 0–29, ORANGE 30–69, RED 70–100. A name or link lookup (no APK) returns *on the list*, *possible match* (with suggestions) or *not found*.

## Architecture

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

The design, API contract and decisions are in [docs/SPEC.md](docs/SPEC.md); the test plan and results are in [docs/TEST_PLAN.md](docs/TEST_PLAN.md).

## Tech stack

| Layer | Tools |
|---|---|
| Core engine | Python 3.11+, Pydantic v2, androguard (manifest only), rapidfuzz, PyYAML |
| API | FastAPI, uvicorn, python-multipart (streaming upload guard) |
| CLI | Typer, rich |
| Web | Vanilla HTML, CSS and JavaScript modules — no framework, no build step; installable PWA |
| Quality | pytest, pytest-cov, Hypothesis, Playwright, ruff, gitleaks, GitHub Actions |
| Delivery | Docker |

## Quick start

**With pip** (Python 3.11 or 3.12):

```bash
git clone https://github.com/mhussainx94/qarz-xray.git
cd qarz-xray
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e .
qarzxray serve                                       # open http://127.0.0.1:8000
```

**With Docker:**

```bash
git clone https://github.com/mhussainx94/qarz-xray.git
cd qarz-xray
docker build -t qarz-xray .
docker run --rm -p 8000:8000 qarz-xray               # open http://127.0.0.1:8000
```

To open it on a phone on the same Wi-Fi, run `qarzxray serve --host 0.0.0.0` and visit `http://<laptop-ip>:8000`. No internet connection is needed while it runs. Tap **Try a sample** to see a full report without an APK.

**Run the tests:**

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest --cov=qarzxray
# Browser tests (optional):
pip install -e ".[e2e]" && python -m playwright install chromium && pytest -m e2e
```

## Using the CLI

```bash
qarzxray lookup "Some Loan App"                 # name, Play Store link or package ID
qarzxray lookup "https://play.google.com/store/apps/details?id=pk.example.app" --json
qarzxray scan path/to/app.apk                   # coloured verdict, findings, advice
qarzxray scan path/to/app.apk --json --lang ur  # full ScanReport as JSON, Urdu text
qarzxray scan-dir path/to/folder --out report.csv   # or report.json; one row per APK
qarzxray whitelist-info                         # source, date and size of the SECP list
```

Exit codes make it usable in scripts and CI: `0` GREEN / listed, `1` ORANGE / possible match, `2` RED / not listed, `3` input error. `scan-dir` never stops on a bad file; it writes the error code in that row.

## Data sources and how to refresh the whitelist

- **SECP list of digital lending apps** — [SECP website](https://www.secp.gov.pk/document/digital-lending-apps-being-run-and-administered-by-duly-licensed-lending-nbfcs/). Copied by hand into [`data/secp_whitelist.json`](data/secp_whitelist.json) with the list's "as of" date; package IDs come from the official Play Store links SECP lists. Every result shows that date. Run `qarzxray whitelist-info` to see the current source, date and entry count.
- **Permission rules** — [`data/permission_rules.yaml`](data/permission_rules.yaml): 21 Android permissions in three tiers (SECP-restricted, sensitive, common) and 6 capabilities, each explained in English and Urdu with its source. References: SECP's restriction on contacts and photo-gallery access, and Android's [`Manifest.permission`](https://developer.android.com/reference/android/Manifest.permission) reference.

To refresh the list when SECP publishes a new PDF:

```bash
pip install -e ".[dev]"                                  # includes pdfplumber
python scripts/update_whitelist.py path/to/secp.pdf --dry-run   # review parsed rows
python scripts/update_whitelist.py path/to/secp.pdf      # writes data/secp_whitelist.json
```

Then set `meta.as_of` to the date printed on the PDF, check every entry by hand (the JSON is the source of truth, not the script), run `pytest`, and commit `data/secp_whitelist.json` alone.

## Privacy and security

- **Nothing is kept.** Uploads stream into a private temporary folder, the client's file name is never used, and the file is deleted in a `finally` block after every scan; leftovers are cleaned at start-up. No accounts, cookies, analytics or database.
- **The APK is untrusted data.** Only the manifest, resources and certificates are read with androguard's `APK` class; code is never installed, run or decompiled. Each scan runs in a worker thread with a 30-second limit, and at most four scans run at once.
- **Archive abuse is refused before parsing.** Uploads over 100 MB are cut off while streaming; ZIP headers are checked for more than 20,000 entries or more than 1 GB declared, and the entries the parser reads may declare at most 64 MB each.
- **No script injection.** App names and package IDs are attacker-controlled; the web client builds every element with `textContent`, and a strict Content-Security-Policy plus `nosniff`, `Referrer-Policy` and `Permissions-Policy` headers go on every response.
- **No secrets.** The project needs no API keys; CI scans the history with gitleaks. Errors never include stack traces.

The full threat review is in [docs/TEST_PLAN.md §10.2](docs/TEST_PLAN.md#102-threat-review-spec-7).

## Limitations and disclaimer

- Qarz X-Ray is an **awareness tool, not legal advice**. Always confirm on SECP's website.
- The SECP list is a **hand-curated copy** of SECP's PDF and can be out of date or incomplete between refreshes — check the "as of" date on every result.
- The scan reads **declared permissions only**. It does not run the app or watch its behaviour, inspect network traffic, or judge interest rates and loan terms.
- It cannot check apps **already installed** on a phone; you need the APK file.
- The official-build check works only for apps whose signing-certificate fingerprint has been added to the list.
- Urdu texts are marked for native-speaker review; wording may still improve.
- A red verdict means "not on SECP's list" or "not the official version", not a statement about the people behind an app.

## Roadmap

- A native Android app that scans the apps already installed on a phone in one tap.
- Community reviews of the permission rules, with proposals through GitHub issues.
- More languages (Punjabi, Sindhi, Pashto) alongside Urdu and English.

## Contributing

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) for setup, tests, how to propose a permission rule, how to update the whitelist and the commit style. Bug reports and rule proposals have their own [issue templates](.github/ISSUE_TEMPLATE).

## Team contributions

Solo project: **Muhammad Hussain** — design, development, testing, documentation.

## Licence

[MIT](LICENSE) © Muhammad Hussain. The SECP list is public information from SECP; fonts and icons keep their own licences (below).

## Acknowledgements

- **Libraries:** [androguard](https://github.com/androguard/androguard) (with [apkInspector](https://github.com/erev0s/apkInspector)), [rapidfuzz](https://github.com/rapidfuzz/RapidFuzz), [PyYAML](https://pyyaml.org/), [Pydantic](https://docs.pydantic.dev/), [FastAPI](https://fastapi.tiangolo.com/), [uvicorn](https://www.uvicorn.org/), [python-multipart](https://github.com/Kludex/python-multipart), [Typer](https://typer.tiangolo.com/), [rich](https://github.com/Textualize/rich); for development and tests: [pytest](https://pytest.org/), [pytest-cov](https://github.com/pytest-dev/pytest-cov), [HTTPX](https://www.python-httpx.org/), [Hypothesis](https://hypothesis.works/), [ruff](https://docs.astral.sh/ruff/), [pdfplumber](https://github.com/jsvine/pdfplumber), [Playwright](https://playwright.dev/python/) and [pytest-playwright](https://github.com/microsoft/playwright-pytest).
- **Fonts:** [Inter](https://rsms.me/inter/) and [Noto Nastaliq Urdu](https://github.com/notofonts/nastaliq), both under the SIL Open Font License 1.1 (copies in [`web/fonts/`](web/fonts)), packaged by [Fontsource](https://fontsource.org/).
- **Icons:** [Lucide](https://lucide.dev/), ISC licence ([`web/icons/LICENSE-lucide.txt`](web/icons/LICENSE-lucide.txt)).
- **Data source:** the [Securities and Exchange Commission of Pakistan (SECP)](https://www.secp.gov.pk/) list of digital lending apps run by licensed lending NBFCs.
- **AI assistance:** development was assisted by [Claude Code](https://claude.com/claude-code) (Anthropic).
- Built for AWS × IEEE HACKDAY at NUTECH, December 2026.

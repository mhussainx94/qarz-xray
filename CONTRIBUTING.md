# Contributing to Qarz X-Ray

Thank you for helping borrowers check loan apps before they install them. This guide covers setup, tests, proposing a permission rule, updating the SECP whitelist, and the commit style. The design is in [docs/SPEC.md](docs/SPEC.md) and the test plan in [docs/TEST_PLAN.md](docs/TEST_PLAN.md).

## Setup

You need Python 3.11 or 3.12 and git. Linux, macOS and WSL use the commands below; on Windows PowerShell activate with `.venv\Scripts\activate`.

```bash
git clone https://github.com/mhussainx94/qarz-xray.git
cd qarz-xray
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"            # app + pytest, ruff, hypothesis, pdfplumber
qarzxray serve                     # http://127.0.0.1:8000
```

The install must be editable (`-e`) so the app finds `data/` and `web/` in your checkout. `QARZXRAY_HOME` can point elsewhere (the Docker image uses `/app`).

Project layout: the decisions live in `qarzxray/` (a pure library), `api/` and `qarzxray/cli.py` are thin adapters over `qarzxray/scanner.py`, the web client is plain HTML/CSS/JS in `web/` with no build step, and the rules and whitelist are data files in `data/`. Every threshold and limit lives in `qarzxray/config.py`.

## Tests

```bash
ruff check . && ruff format --check . && pytest --cov=qarzxray
```

All three must pass before a commit; CI runs them on Python 3.11 and 3.12 and fails below 80 % coverage. The browser tests are skipped by default:

```bash
pip install -e ".[e2e]"
python -m playwright install chromium
pytest -m e2e
```

Ground rules the tests enforce:

- **Fictional data only.** Tests, fixtures and sample reports use made-up apps (`Test Lender`, `Demo Cash`, `FastQarz Demo`…). Real company and app names appear only in `data/secp_whitelist.json`.
- **No APK files in the repo.** Real-parser tests zip the binary manifests in `tests/fixtures/axml/` into a temporary APK at test time.
- **Bilingual always.** Every user-facing text has English and Urdu; `web/i18n/en.json` and `ur.json` keep identical keys. Mark new Urdu with `TODO review Urdu` (YAML or Python comment) or list the key in the `_note` of `ur.json`.
- **Honest wording.** No user-facing text may contain "scam", "fraud", "fake", "دھوکہ" or "فراڈ" — use factual phrases such as "Not found on SECP's approved list".
- **Safe DOM.** App labels and package names are attacker-controlled. The web client builds elements with `createElement` / `textContent` only — never `innerHTML`, `outerHTML` or `insertAdjacentHTML`.
- **No network at runtime.** No CDNs or external APIs; fonts and icons are self-hosted.

## Proposing a permission rule

Open an issue with the **Rule proposal** template first, so the wording and tier can be discussed. Then:

1. Edit [`data/permission_rules.yaml`](data/permission_rules.yaml). A permission needs `id` (short form), `permission` (full name), `tier` (`restricted` only for access SECP restricts; `high` for harassment or surveillance; `explain` for often-legitimate access), `category`, `icon` (a [Lucide](https://lucide.dev/icons) name), `title_en`, `title_ur`, `why_en`, `why_ur` and `source` (`secp` or `model`). A capability lists `requires_all` and/or `requires_any`, a `severity` and the same texts.
2. Keep titles short and factual, written from the user's side ("Reads your contact list"). Explain *why it matters* in `why_*`.
3. Bump `version` at the top of the file (`YYYY.MM.DD`).
4. If you used a new icon, rebuild the sprite from a local copy of `lucide-static`: `python scripts/build_icon_sprite.py path/to/lucide-static/icons`.
5. Regenerate the sample reports: `python scripts/make_samples.py` (a test fails if they drift).
6. Add or update a test in `tests/unit/test_rules.py`, run the full test command, and open a pull request that links the issue and the source for the rule.

## Updating the SECP whitelist

The shipped list is a hand-checked copy of SECP's PDF. When SECP publishes a new one:

1. Download the PDF from [SECP's page](https://www.secp.gov.pk/document/digital-lending-apps-being-run-and-administered-by-duly-licensed-lending-nbfcs/) into a folder **outside** the repository.
2. `python scripts/update_whitelist.py path/to/file.pdf --dry-run` — read the parsed rows and the list of rows it could not parse.
3. `python scripts/update_whitelist.py path/to/file.pdf` — writes `data/secp_whitelist.json`, keeping existing aliases, categories and certificate fingerprints.
4. Check every entry by hand: NBFC name, app name, `package_id` from the official Play Store link SECP lists (`null` if there is none), Urdu `aliases` where useful. Set `meta.as_of` to the date on the PDF and `meta.retrieved_on` to today.
5. `signing_cert_sha256` is optional: add it only from an APK of the official app that you pulled from your own phone (`qarzxray scan app.apk --json` prints `cert_sha256`).
6. Run `pytest` and `qarzxray whitelist-info`, then commit `data/secp_whitelist.json` on its own with a message such as `chore: update SECP whitelist to <date>`.

## Commit style

- [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`, `ci:` — small, one change each.
- Stage files explicitly by path. Never `git add .`, `git add -A` or `git commit -a`.
- Never commit APKs (`*.apk`), `demo-apks/`, `uploads/`, `.env` files, editor or OS files, or local AI-tool files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.agent/`).
- Run `ruff check . && ruff format --check . && pytest` before every commit; do not commit failing code.
- Bug fixes come with a test that fails without the fix. Report bugs with the **Bug report** issue template (steps, expected, actual, screenshot).

By contributing you agree that your work is released under the [MIT License](LICENSE).

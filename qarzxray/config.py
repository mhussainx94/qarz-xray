"""Central configuration: paths, limits and thresholds (docs/SPEC.md §3.3, §4, §7).

Every tunable number lives here so behaviour can be reviewed in one place.
Other modules import from this file; they never hard-code these values.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

# --- Paths -----------------------------------------------------------------
# QARZXRAY_HOME points at the folder that contains data/ and web/. A source checkout
# (editable install) defaults to the repository root; the Docker image sets /app.
PROJECT_ROOT = Path(os.environ.get("QARZXRAY_HOME") or Path(__file__).resolve().parents[1])
DATA_DIR = PROJECT_ROOT / "data"
WEB_DIR = PROJECT_ROOT / "web"
WHITELIST_PATH = DATA_DIR / "secp_whitelist.json"
RULES_PATH = DATA_DIR / "permission_rules.yaml"

# --- Upload and archive limits (SPEC §4, §7) --------------------------------
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB, enforced while streaming
UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MB read size
ZIP_MAGIC = b"PK\x03\x04"
MAX_ARCHIVE_ENTRIES = 20_000
MAX_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024  # 1 GB declared total (local or central size)
# Entries androguard actually inflates (AndroidManifest.xml, resources.arsc, META-INF/*) may
# each declare at most this much. Real manifests are well under 1 MB; resources.arsc is
# rarely above 20 MB. Bounds the parser's memory use per scan.
MAX_PARSED_ENTRY_BYTES = 64 * 1024 * 1024
SCAN_TIMEOUT_SECONDS = 30
# A scan that times out keeps running in its worker thread (threads cannot be killed). At most
# this many scans may run at once; when all are busy, new scans get 429 RATE_LIMITED.
MAX_CONCURRENT_SCANS = 4
# Room for multipart boundaries and part headers on top of the file itself. A request whose
# declared or streamed body exceeds MAX_UPLOAD_BYTES + this is refused with FILE_TOO_LARGE.
MULTIPART_OVERHEAD_BYTES = 64 * 1024
# Private folder for uploads in progress (mode 0700). Only files named UPLOAD_PREFIX* are
# ever written or cleaned there; the client's filename is never used on disk.
UPLOAD_DIR = Path(tempfile.gettempdir()) / "qarzxray-uploads"
UPLOAD_PREFIX = "upload-"

# --- Whitelist matching (rapidfuzz scores, 0-100) ---------------------------
NAME_MATCH_THRESHOLD = 90  # >= this: LISTED
NAME_SUGGEST_THRESHOLD = 70  # 70-89: POSSIBLE_MATCH with suggestions
IMPERSONATION_THRESHOLD = 88  # label this similar to an approved app, different package
MAX_SUGGESTIONS = 3
MAX_QUERY_CHARS = 200  # lookup queries are cut to this length before matching

# --- Risk score bands and weights (SPEC §3.3) -------------------------------
GREEN_MAX = 29
ORANGE_MIN = 30
ORANGE_MAX = 69
RED_MIN = 70
RED_MAX = 100
IMPERSONATION_MIN_SCORE = 85  # floor for IMPERSONATION and NOT_OFFICIAL_BUILD

GREEN_EXPLAIN_WEIGHT = 5
ORANGE_WEIGHTS = {"restricted": 8, "high": 4, "capability": 6}
RED_WEIGHTS = {"restricted": 6, "high": 3, "capability": 4}

# --- Reports ----------------------------------------------------------------
REPORT_SCHEMA_VERSION = "1.0"

# --- Wording (SPEC §3.3) ----------------------------------------------------
# No user-facing string may contain these words. Enforced by TC-38.
FORBIDDEN_WORDS = ("scam", "fraud", "fake", "دھوکہ", "دھوکا", "فراڈ")

"""Static APK reader (docs/SPEC.md §2.3, §7). Implemented in Phase 1.

Public API:
    parse_apk(path: Path) -> AppInfo

Steps, in this order:
    1. Reject files larger than config.MAX_UPLOAD_BYTES.
    2. Check the first bytes equal config.ZIP_MAGIC.
    3. Read the ZIP central directory only (zipfile.infolist, nothing decompressed):
       at most config.MAX_ARCHIVE_ENTRIES entries and config.MAX_UNCOMPRESSED_BYTES in total.
    4. Parse with androguard's APK class: package, label, version name/code, min/target SDK,
       requested permissions, signing certificates (SHA-256 of each certificate's DER bytes).
    5. Compute the SHA-256 of the whole file.

Errors: raise typed exceptions that map 1:1 to the API error codes in SPEC §4
(NOT_AN_APK, FILE_TOO_LARGE, SUSPICIOUS_ARCHIVE, UNREADABLE_APK). Wrap every androguard
exception — never let one escape.

Never install, execute or decompile app code: androguard's APK class only, never AnalyzeAPK.
androguard 4.x logs heavily through loguru; silence or lower its logging here.
"""

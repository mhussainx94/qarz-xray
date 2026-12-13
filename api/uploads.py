"""Upload guard (docs/SPEC.md §7). Implemented in Phase 2.

- Stream the upload in config.UPLOAD_CHUNK_BYTES chunks to a NamedTemporaryFile inside a
  private temp directory; abort with FILE_TOO_LARGE as soon as config.MAX_UPLOAD_BYTES is passed.
- The client's filename is never used on disk.
- Always delete the temp file in a finally block; clean the temp directory on startup.
- Archive checks (ZIP magic, entry count, declared uncompressed size) are done by
  qarzxray.apk_parser before androguard runs.
"""

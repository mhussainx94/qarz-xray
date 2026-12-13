"""API error codes and bilingual messages (docs/SPEC.md §4). Implemented in Phase 2.

| HTTP | Code               |
|------|--------------------|
| 400  | EMPTY_QUERY        |
| 400  | NO_FILE            |
| 413  | FILE_TOO_LARGE     |
| 415  | NOT_AN_APK         |
| 422  | SUSPICIOUS_ARCHIVE |
| 422  | UNREADABLE_APK     |
| 429  | RATE_LIMITED       |
| 500  | INTERNAL           |

Each code has message_en and message_ur (copy deck: SPEC §6.8). Response body shape:
    {"error": {"code": "...", "message_en": "...", "message_ur": "..."}}
"""

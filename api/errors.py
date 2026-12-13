"""API error codes and bilingual messages (docs/SPEC.md §4).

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

Public API:
    ERRORS: dict[str, ErrorInfo]          # code -> HTTP status + messages
    ApiError(code)                        # raise inside a route; handled in main.py
    error_body(code) -> dict
    error_response(code, headers=None) -> JSONResponse
    all_texts() -> list[str]              # for the wording tests (TC-38, TC-39)

Messages never include request data (file names, labels) and never a traceback.
TODO review Urdu: messages marked "new" are not in the copy deck yet.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi.responses import JSONResponse


@dataclass(frozen=True)
class ErrorInfo:
    status: int
    message_en: str
    message_ur: str


ERRORS: dict[str, ErrorInfo] = {
    "EMPTY_QUERY": ErrorInfo(  # new — TODO review Urdu
        400,
        "Type an app name or paste a Play Store link.",
        "ایپ کا نام لکھیں یا پلے اسٹور لنک پیسٹ کریں۔",
    ),
    "NO_FILE": ErrorInfo(  # new — TODO review Urdu
        400,
        "Choose an APK file to scan.",
        "اسکین کرنے کے لیے APK فائل منتخب کریں۔",
    ),
    "FILE_TOO_LARGE": ErrorInfo(  # deck
        413,
        "This file is too large (max 100 MB).",
        "یہ فائل بہت بڑی ہے (زیادہ سے زیادہ 100 MB)۔",
    ),
    "NOT_AN_APK": ErrorInfo(  # deck
        415,
        "This file is not an APK.",
        "یہ فائل APK نہیں ہے۔",
    ),
    "SUSPICIOUS_ARCHIVE": ErrorInfo(  # new — TODO review Urdu
        422,
        "This file is built in an unusual way, so we did not open it.",
        "یہ فائل غیر معمولی طریقے سے بنی ہے، اس لیے ہم نے اسے نہیں کھولا۔",
    ),
    "UNREADABLE_APK": ErrorInfo(  # deck
        422,
        "We couldn't read this app file.",
        "ہم یہ ایپ فائل نہیں پڑھ سکے۔",
    ),
    "RATE_LIMITED": ErrorInfo(  # new — TODO review Urdu
        429,
        "Too many checks at once. Please wait a minute and try again.",
        "ایک ساتھ بہت زیادہ جانچ ہو رہی ہے۔ ایک منٹ رک کر دوبارہ کوشش کریں۔",
    ),
    "INTERNAL": ErrorInfo(  # same text as web error.generic
        500,
        "Something went wrong. Please try again.",
        "کچھ غلط ہو گیا۔ دوبارہ کوشش کریں۔",
    ),
}


class ApiError(Exception):
    """An expected error with one of the codes above. Unknown codes become INTERNAL."""

    def __init__(self, code: str) -> None:
        self.code = code if code in ERRORS else "INTERNAL"
        self.status = ERRORS[self.code].status
        super().__init__(self.code)


def error_body(code: str) -> dict[str, dict[str, str]]:
    info = ERRORS.get(code)
    if info is None:
        code, info = "INTERNAL", ERRORS["INTERNAL"]
    return {"error": {"code": code, "message_en": info.message_en, "message_ur": info.message_ur}}


def error_response(code: str, headers: dict[str, str] | None = None) -> JSONResponse:
    body = error_body(code)
    status = ERRORS[body["error"]["code"]].status
    return JSONResponse(body, status_code=status, headers=headers)


def all_texts() -> list[str]:
    """Every English and Urdu error message (used by the wording tests)."""
    return [text for info in ERRORS.values() for text in (info.message_en, info.message_ur)]

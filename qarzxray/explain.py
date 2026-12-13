"""Bilingual result text (docs/SPEC.md §6.6, §6.8).

Public API:
    REASON_LEVEL: dict[Reason, Level]          # the colour each reason code always has
    verdict_text(level, reason, app_name: str | None = None,
                 similar_name: str | None = None, *, secp_restricted: bool = True) -> dict
        # title_en, title_ur, summary_en, summary_ur, advice_en (list), advice_ur (list)
    status_text(status, entry=None) -> dict
        # status_text_en, status_text_ur for name / link lookups

Name parameters (both are approved app names from the whitelist, never an APK's label):
    app_name      the listed app whose package ID the APK uses   (NOT_OFFICIAL_BUILD)
    similar_name  the listed app whose name the APK's label copies (IMPERSONATION)
    secp_restricted  LISTED_RISKY only: True when at least one finding is in SECP's
                     restricted tier. When False the title does not claim SECP restricts the
                     access (the risk then comes from high-tier findings or capabilities).

Rules:
    - This module is the single source of verdict, advice and lookup-status texts; the web
      client only displays what the API returns (SPEC §6.6).
    - Every string exists in English and Urdu; start from the copy deck in SPEC §6.8.
    - Never use any word in config.FORBIDDEN_WORDS (tested by TC-38).

TODO review Urdu: every Urdu string below must be checked by a native speaker. Strings taken
from the SPEC §6.8 copy deck are marked "deck"; the others are new.
"""

from __future__ import annotations

from typing import Any

from qarzxray.models import Level, Reason, WhitelistEntry, WhitelistStatus

REASON_LEVEL: dict[Reason, Level] = {
    Reason.NOT_OFFICIAL_BUILD: Level.RED,
    Reason.IMPERSONATION: Level.RED,
    Reason.NOT_LISTED: Level.RED,
    Reason.LISTED_RISKY: Level.ORANGE,
    Reason.LISTED_CLEAN: Level.GREEN,
}

# Pair = (English, Urdu). Templates use {app}; each has a variant for when no name is known.
Pair = tuple[str, str]

# --------------------------------------------------------------------------- titles

_TITLES: dict[Reason, Pair] = {
    Reason.NOT_LISTED: (  # deck
        "Not found on SECP's approved list",
        "یہ ایپ SECP کی منظور شدہ فہرست میں نہیں ملی",
    ),
    Reason.IMPERSONATION: (  # deck
        "Looks like {app}, but it is not the official app",
        "یہ {app} جیسی لگتی ہے، مگر یہ اصل ایپ نہیں ہے",
    ),
    Reason.NOT_OFFICIAL_BUILD: (  # deck
        "Uses {app}'s name, but is not the official version",
        "یہ {app} کا نام استعمال کرتی ہے، مگر یہ اصل ورژن نہیں ہے",
    ),
    Reason.LISTED_RISKY: (  # deck
        "Approved, but asks for access SECP restricts",
        "منظور شدہ ہے، مگر وہ اجازتیں مانگتی ہے جن پر SECP نے پابندی لگائی ہے",
    ),
    Reason.LISTED_CLEAN: (  # deck
        "Approved, and its permissions look normal",
        "منظور شدہ ہے، اور اس کی اجازتیں عام لگتی ہیں",
    ),
}

_TITLES_UNNAMED: dict[Reason, Pair] = {
    Reason.IMPERSONATION: (  # new — TODO review Urdu
        "Looks like an approved app, but it is not the official app",
        "یہ ایک منظور شدہ ایپ جیسی لگتی ہے، مگر یہ اصل ایپ نہیں ہے",
    ),
    Reason.NOT_OFFICIAL_BUILD: (  # new — TODO review Urdu
        "Uses an approved app's name, but is not the official version",
        "یہ ایک منظور شدہ ایپ کا نام استعمال کرتی ہے، مگر یہ اصل ورژن نہیں ہے",
    ),
}

_TITLE_RISKY_NOT_SECP: Pair = (  # new — TODO review Urdu
    "Approved, but asks for sensitive access",
    "منظور شدہ ہے، مگر حساس اجازتیں مانگتی ہے",
)

# --------------------------------------------------------------------------- summaries

_SUMMARIES: dict[Reason, Pair] = {
    Reason.NOT_LISTED: (  # new — TODO review Urdu
        "This app's package ID is not on SECP's list of approved digital lending apps. "
        "SECP says lending apps that are not on its list are not authorised.",
        "اس ایپ کا پیکیج آئی ڈی SECP کی منظور شدہ ڈیجیٹل قرض ایپس کی فہرست میں نہیں ہے۔ "
        "SECP کے مطابق جو قرض ایپس اس فہرست میں نہیں ہیں، وہ مجاز نہیں ہیں۔",
    ),
    Reason.IMPERSONATION: (  # new — TODO review Urdu
        "Its name is very similar to {app}, which is on SECP's list, but its package ID is "
        "different. It is not the app SECP approved.",
        "اس کا نام SECP کی فہرست میں شامل ایپ {app} سے بہت ملتا جلتا ہے، مگر اس کا پیکیج "
        "آئی ڈی مختلف ہے۔ یہ وہ ایپ نہیں جسے SECP نے منظور کیا ہے۔",
    ),
    Reason.NOT_OFFICIAL_BUILD: (  # new — TODO review Urdu
        "It uses the package ID of {app}, which is on SECP's list, but it does not carry "
        "{app}'s official signature. It is not the version the approved lender published.",
        "یہ SECP کی فہرست میں شامل ایپ {app} کا پیکیج آئی ڈی استعمال کرتی ہے، مگر اس پر "
        "{app} کے اصل دستخط نہیں ہیں۔ یہ منظور شدہ ادارے کا جاری کردہ ورژن نہیں ہے۔",
    ),
    Reason.LISTED_RISKY: (  # new — TODO review Urdu
        "This app is on SECP's approved list, but it asks for permissions that can expose "
        "your contacts, photos or messages. Check the list below before you allow them.",
        "یہ ایپ SECP کی منظور شدہ فہرست میں شامل ہے، مگر یہ ایسی اجازتیں مانگتی ہے جن سے آپ "
        "کے رابطے، تصاویر یا پیغامات دوسروں تک پہنچ سکتے ہیں۔ اجازت دینے سے پہلے نیچے دی گئی "
        "فہرست دیکھ لیں۔",
    ),
    Reason.LISTED_CLEAN: (  # new — TODO review Urdu
        "This app is on SECP's approved list and asks only for common permissions.",
        "یہ ایپ SECP کی منظور شدہ فہرست میں شامل ہے اور صرف عام اجازتیں مانگتی ہے۔",
    ),
}

_SUMMARIES_UNNAMED: dict[Reason, Pair] = {
    Reason.IMPERSONATION: (  # new — TODO review Urdu
        "Its name is very similar to an app on SECP's list, but its package ID is different. "
        "It is not the app SECP approved.",
        "اس کا نام SECP کی فہرست میں شامل ایک ایپ سے بہت ملتا جلتا ہے، مگر اس کا پیکیج آئی ڈی "
        "مختلف ہے۔ یہ وہ ایپ نہیں جسے SECP نے منظور کیا ہے۔",
    ),
    Reason.NOT_OFFICIAL_BUILD: (  # new — TODO review Urdu
        "It uses the package ID of an app on SECP's list, but it does not carry that app's "
        "official signature. It is not the version the approved lender published.",
        "یہ SECP کی فہرست میں شامل ایک ایپ کا پیکیج آئی ڈی استعمال کرتی ہے، مگر اس پر اُس ایپ "
        "کے اصل دستخط نہیں ہیں۔ یہ منظور شدہ ادارے کا جاری کردہ ورژن نہیں ہے۔",
    ),
}

# --------------------------------------------------------------------------- advice

_ADVICE: dict[str, Pair] = {
    "dont_install": ("Don't install this app.", "یہ ایپ انسٹال نہ کریں۔"),  # deck
    "use_listed": (  # deck
        "Borrow only from apps on SECP's list.",
        "صرف SECP کی فہرست میں شامل ایپس سے قرض لیں۔",
    ),
    "revoke": (  # deck
        "If it's installed, turn off contacts and photos access in Settings.",
        "اگر انسٹال ہے تو سیٹنگز میں رابطوں اور تصاویر کی اجازت بند کر دیں۔",
    ),
    "report": (  # deck
        "If you face harassment, report it to the authorities.",
        "ہراسانی کی صورت میں متعلقہ اداروں کو رپورٹ کریں۔",
    ),
    "official_store": (  # new — TODO review Urdu
        "Install approved apps only from their official Play Store links.",
        "منظور شدہ ایپس صرف ان کے سرکاری پلے اسٹور لنک سے انسٹال کریں۔",
    ),
    "deny_access": (  # new — TODO review Urdu
        "If you install it, don't allow access to your contacts, photos or messages.",
        "اگر آپ اسے انسٹال کریں تو رابطوں، تصاویر یا پیغامات تک رسائی کی اجازت نہ دیں۔",
    ),
    "read_terms": (  # new — TODO review Urdu
        "Read the loan amount, fees and repayment date carefully before you borrow.",
        "قرض لینے سے پہلے رقم، فیس اور واپسی کی تاریخ غور سے پڑھ لیں۔",
    ),
}

_ADVICE_BY_REASON: dict[Reason, tuple[str, ...]] = {
    Reason.NOT_LISTED: ("dont_install", "use_listed", "revoke", "report"),
    Reason.IMPERSONATION: ("dont_install", "official_store", "revoke", "report"),
    Reason.NOT_OFFICIAL_BUILD: ("dont_install", "official_store", "revoke", "report"),
    Reason.LISTED_RISKY: ("deny_access", "revoke", "report"),
    Reason.LISTED_CLEAN: ("official_store", "read_terms"),
}

# --------------------------------------------------------------------------- lookup status

_STATUS: dict[WhitelistStatus, Pair] = {
    WhitelistStatus.LISTED: (  # new — TODO review Urdu
        "Found on SECP's approved list: {app} ({nbfc}).",
        "SECP کی منظور شدہ فہرست میں موجود ہے: {app} ({nbfc})۔",
    ),
    WhitelistStatus.POSSIBLE_MATCH: (  # new — TODO review Urdu
        "No exact match on SECP's approved list. Did you mean one of these?",
        "SECP کی منظور شدہ فہرست میں بالکل یہی نام نہیں ملا۔ کیا آپ کی مراد ان میں سے کوئی ایپ ہے؟",
    ),
    WhitelistStatus.NOT_LISTED: (  # new — TODO review Urdu
        "Not found on SECP's approved list.",
        "یہ ایپ SECP کی منظور شدہ فہرست میں نہیں ملی۔",
    ),
}

_STATUS_LISTED_UNNAMED: Pair = (  # new — TODO review Urdu
    "Found on SECP's approved list.",
    "SECP کی منظور شدہ فہرست میں موجود ہے۔",
)


# --------------------------------------------------------------------------- public


def _fill(pair: Pair, **values: str) -> Pair:
    # str.replace, not str.format: names come from data and may contain braces.
    en, ur = pair
    for key, value in values.items():
        en = en.replace("{" + key + "}", value)
        ur = ur.replace("{" + key + "}", value)
    return en, ur


def _clean(name: str | None) -> str | None:
    return name.strip() if name and name.strip() else None


def verdict_text(
    level: Level,
    reason: Reason,
    app_name: str | None = None,
    similar_name: str | None = None,
    *,
    secp_restricted: bool = True,
) -> dict[str, Any]:
    """Title, summary and advice for a verdict, in English and Urdu."""
    level, reason = Level(level), Reason(reason)
    if REASON_LEVEL[reason] != level:
        raise ValueError(f"reason {reason} always has level {REASON_LEVEL[reason]}, not {level}")

    name = {
        Reason.IMPERSONATION: _clean(similar_name),
        Reason.NOT_OFFICIAL_BUILD: _clean(app_name),
    }.get(reason)

    if reason in _TITLES_UNNAMED and name is None:
        title, summary = _TITLES_UNNAMED[reason], _SUMMARIES_UNNAMED[reason]
    else:
        title, summary = _TITLES[reason], _SUMMARIES[reason]
    if reason == Reason.LISTED_RISKY and not secp_restricted:
        title = _TITLE_RISKY_NOT_SECP
    if name is not None:
        title, summary = _fill(title, app=name), _fill(summary, app=name)

    advice = [_ADVICE[key] for key in _ADVICE_BY_REASON[reason]]
    return {
        "title_en": title[0],
        "title_ur": title[1],
        "summary_en": summary[0],
        "summary_ur": summary[1],
        "advice_en": [en for en, _ in advice],
        "advice_ur": [ur for _, ur in advice],
    }


def status_text(status: WhitelistStatus, entry: WhitelistEntry | None = None) -> dict[str, str]:
    """Whitelist status sentence for a name / link lookup, in English and Urdu."""
    status = WhitelistStatus(status)
    if status == WhitelistStatus.LISTED:
        pair = (
            _fill(_STATUS[status], app=entry.app_name, nbfc=entry.nbfc)
            if entry is not None
            else _STATUS_LISTED_UNNAMED
        )
    else:
        pair = _STATUS[status]
    return {"status_text_en": pair[0], "status_text_ur": pair[1]}


def all_texts() -> list[str]:
    """Every English and Urdu template in this module (used by the wording tests)."""
    pairs: list[Pair] = [
        *_TITLES.values(),
        *_TITLES_UNNAMED.values(),
        _TITLE_RISKY_NOT_SECP,
        *_SUMMARIES.values(),
        *_SUMMARIES_UNNAMED.values(),
        *_ADVICE.values(),
        *_STATUS.values(),
        _STATUS_LISTED_UNNAMED,
    ]
    return [text for pair in pairs for text in pair]

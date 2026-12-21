"""Field extraction (date, movie, ticket, utility, chatapp) from OCR text."""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_MONTH_PAT = "|".join(sorted(MONTHS.keys(), key=len, reverse=True))


def _normalize_ocr_year(raw_year: str) -> int | None:
    """Normalize 2- or 4-digit OCR year strings (handling common 'c'/'o' -> '0' typos)."""
    cleaned = raw_year.lower().replace("c", "0").replace("o", "0")
    if not cleaned.isdigit():
        return None
    yr = int(cleaned)
    if len(cleaned) == 2:
        yr += 2000
    if 1990 <= yr <= 2099:
        return yr
    return None


def _format_ymd(year: int, month: int, day: int) -> str | None:
    try:
        return datetime(year, month, day).strftime("%Y-%m-%d")
    except ValueError:
        return None


def _file_fallback_date(file_path: str | Path | None) -> str | None:
    if not file_path:
        return None
    p = Path(file_path)
    if not p.exists():
        return None
    stat = p.stat()
    # On Windows st_ctime is creation time; pick the earlier of ctime/mtime for original date.
    ts = min(stat.st_ctime, stat.st_mtime) if os.name == "nt" else stat.st_mtime
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def _file_fallback_year(file_path: str | Path | None) -> int:
    if file_path and Path(file_path).exists():
        stat = Path(file_path).stat()
        ts = min(stat.st_ctime, stat.st_mtime) if os.name == "nt" else stat.st_mtime
        return datetime.fromtimestamp(ts).year
    return datetime.now().year


def extract_date(text: str, file_path: str | Path | None = None) -> str | None:
    """Extract a date (YYYY-MM-DD or YYYY-MM) from noisy OCR text.

    Tolerates glued tokens like 'Wed,26Aug/11:30AM', 'MARCH28,2026', '1Feb2011',
    and minor OCR digit typos like '20-Sep-2c26'. Falls back to the file's
    creation date when no date is found in the text.
    """
    if text:
        # 1. ISO-like: 2026-08-26 or 2026/08/26
        m = re.search(r"\b(20\d{2}|19\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", text)
        if m:
            res = _format_ymd(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if res:
                return res

        # 2. DD/MM/YYYY or DD-MM-YYYY (common in Indian tickets/bills)
        m = re.search(r"\b(\d{1,2})[-/](\d{1,2})[-/](20\d{2}|19\d{2})\b", text)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if mo <= 12:
                res = _format_ymd(y, mo, d)
                if res:
                    return res
            elif d <= 12:
                # US MM/DD/YYYY fallback
                res = _format_ymd(y, d, mo)
                if res:
                    return res

        # 3. DD[-/ ]Mon[-/ ]YYYY (tolerates glued text and '2c26' OCR typo; requires 4-digit year)
        m = re.search(
            rf"(1\d|2\d|3[01]|0?[1-9])\s*[-/,]?\s*({_MONTH_PAT})\s*[-/,]?\s*(\d[0-9co]{{3}})(?![:\d])",
            text,
            re.IGNORECASE,
        )
        if m:
            day = int(m.group(1))
            month = MONTHS[m.group(2).lower()]
            year = _normalize_ocr_year(m.group(3))
            if year:
                res = _format_ymd(year, month, day)
                if res:
                    return res

        # 4. Month DD, YYYY (e.g., MARCH28,2026 or Aug 26, 2026)
        m = re.search(
            rf"\b({_MONTH_PAT})\s*[-/,]?\s*(\d{{1,2}})\s*[,/-]?\s*(\d[0-9co]{{3}})\b",
            text,
            re.IGNORECASE,
        )
        if m:
            month = MONTHS[m.group(1).lower()]
            day = int(m.group(2))
            year = _normalize_ocr_year(m.group(3))
            if year:
                res = _format_ymd(year, month, day)
                if res:
                    return res

        # 5. DDMon without year (e.g., Wed,26Aug/11:30AM or Sun,13SepI07:00PM)
        m = re.search(
            rf"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun|Sar)[,\s]*(\d{{1,2}})\s*({_MONTH_PAT})",
            text,
            re.IGNORECASE,
        )
        if m:
            day = int(m.group(1))
            month = MONTHS[m.group(2).lower()]
            year = _file_fallback_year(file_path)
            res = _format_ymd(year, month, day)
            if res:
                return res

        # 6. Month YYYY (utility bills, e.g., Aug 2026)
        m = re.search(
            rf"\b({_MONTH_PAT})\s*[-/,]?\s*(20\d{{2}})\b",
            text,
            re.IGNORECASE,
        )
        if m:
            month = MONTHS[m.group(1).lower()]
            year = int(m.group(2))
            return f"{year:04d}-{month:02d}"

    return _file_fallback_date(file_path)


def extract_movie_fields(text: str, file_path: str | Path | None = None) -> dict[str, Any]:
    """Extract movie_name, cinema, and date from movie ticket OCR text."""
    fields: dict[str, Any] = {"date": extract_date(text, file_path)}

    # Movie name usually appears at the beginning before language/rating/format tags
    cleaned = re.sub(r"^(?:Order\s*Details|M-?Ticket)\s*", "", text, flags=re.IGNORECASE).strip()
    m = re.search(
        r"^(.{2,60}?)(?=\s*(?:\((?:Hindi|English|Tamil|Telugu|Malayalam|Kannada|U/A|UA|U|A|DOLBY)[^)]*\)|"
        r"[-|]\s*(?:Hindi|English|Tamil|Telugu)|"
        r"\b(?:U/A|UIAI|UA|2D|3D|IMAX|M-?Ticke[tr]|Hindi|English)\b|U/A|12D|\d+HR))",
        cleaned,
        re.IGNORECASE,
    )
    if m:
        title = m.group(1).strip(" :-|")
        # Drop subtitle after colon if very long (e.g., "Toxic: A Fairy Tale..." -> "Toxic")
        if ":" in title and len(title) > 22:
            title = title.split(":", 1)[0].strip()
        title = re.sub(r"([a-z])([A-Z])", r"\1 \2", title)
        if title and len(title) >= 2 and not title.lower().startswith("crder"):
            fields["movie_name"] = title

    # Cinema name
    cinema_patterns = [
        r"\b(PVR(?:\s+[A-Za-z]+){0,2})",
        r"\b(INOX(?:\s+[A-Za-z]+){0,2})",
        r"\b(Cinepol[il]s(?:\s*[:\-]?\s*[A-Za-z0-9& ]{2,25})?)",
        r"\b([A-Za-z]+\s*Cinemas?(?:\s*[:\-]?\s*[A-Za-z ]{2,20})?)",
        r"\b(Fun\s*Cine[mr]a[A-Za-z ]{0,20})",
        r"\b(Miraj\s*Cinemas?)",
    ]
    for pat in cinema_patterns:
        cm = re.search(pat, text, re.IGNORECASE)
        if cm:
            cinema = cm.group(1).strip(" :-,")
            # Normalize common OCR typo "Cinepolls" -> "Cinepolis"
            cinema = re.sub(r"cinepolls", "Cinepolis", cinema, flags=re.IGNORECASE)
            fields["cinema"] = cinema[:30].strip()
            break

    return fields


def _clean_station(raw: str) -> str:
    """Shorten a station/city string like 'JALANDHARCITY(JUC)' -> 'jalandhar'."""
    s = re.sub(r"\([^)]*\)", "", raw).strip()
    s = re.sub(r"\b(?:IRCTC|BOARDING|BOOKED|FROM|TO|AT|JN|CITY|CANT|CANTT|BO|TERMINUS|T|NE|CENTRAL)\b\.?", "", s, flags=re.IGNORECASE)
    s = re.sub(r"(?:CITY|CANTT|CANT|BO)$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"[^A-Za-z ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    words = s.split()
    return words[0] if words else ""


def extract_ticket_fields(text: str, file_path: str | Path | None = None) -> dict[str, Any]:
    """Extract mode (train/flight/bus), route/operator, and date from ticket OCR text."""
    fields: dict[str, Any] = {"date": extract_date(text, file_path)}
    low = text.lower()

    # Mode detection
    if any(k in low for k in ("irctc", "pnr", "sleeper", "train", "boardingfrom", "boarding from", "express", "exp")):
        fields["mode"] = "train"
    elif any(k in low for k in ("flight", "boarding pass", "indigo", "air india", "vistara", "spicejet", "akasa", "airlines")):
        fields["mode"] = "flight"
    elif any(k in low for k in ("redbus", "abhibus", "ksrtc", "msrtc", "volvo", "bus")):
        fields["mode"] = "bus"

    # Route extraction (IRCTC "BoardingFrom To <SRC>(CODE) <DST>(CODE)" or "<SRC> -> <DST>")
    m = re.search(
        r"([A-Z]{3,}[A-Z\s\.]{0,18}?)\s*\([A-Z0-9]{2,5}\)\s+([A-Z]{3,}[A-Z\s\.]{0,18}?)\s*\([A-Z0-9]{2,5}\)",
        text,
    )
    if m:
        src = _clean_station(m.group(1))
        dst = _clean_station(m.group(2))
        if src and dst and src != dst:
            fields["route"] = f"{src}-{dst}"

    if "route" not in fields:
        # Operator fallback
        for op in ("irctc", "indigo", "air india", "vistara", "spicejet", "redbus", "abhibus", "paytm"):
            if op in low:
                fields["operator"] = op
                break

    return fields


_UTILITY_PROVIDERS = [
    (r"\bjio\w*\b|jiountber|jiofibar", "jio"),
    (r"\bairtel\b", "airtel"),
    (r"\bvodafon\w*|vodatone|vodatbre", "vodafone"),
    (r"myli\.in|\bvi\s+bill\b", "vi"),
    (r"\bbsnl\b", "bsnl"),
    (r"\btneb\b", "tneb"),
    (r"\bbescom\b", "bescom"),
    (r"\btata\s*power\b", "tata-power"),
    (r"\badani\b", "adani"),
    (r"\bact\s*fibernet\b|\bact\b.*broadband", "act"),
    (r"\bhathway\b", "hathway"),
    (r"\bflorida\s*pow[eo]r\b|\bfpl\b", "fpl"),
    (r"\bmaine\s*natural\s*gas\b", "maine-gas"),
    (r"\bmahanagar\s*gas\b", "mgl"),
    (r"\bindane\b", "indane"),
    (r"\bverizon\b", "verizon"),
]


def extract_utility_fields(text: str, file_path: str | Path | None = None) -> dict[str, Any]:
    """Extract provider, bill_type, and date from utility bill OCR text."""
    fields: dict[str, Any] = {"date": extract_date(text, file_path)}
    low = text.lower()

    for pat, name in _UTILITY_PROVIDERS:
        if re.search(pat, low):
            fields["provider"] = name
            break

    for btype, keywords in (
        ("broadband", ("broadband", "fibernet", "fiber", "wifi")),
        ("electricity", ("electricity", "power", "kwh", "tneb", "bescom")),
        ("gas", ("natural gas", "gas", "lpg", "cylinder")),
        ("mobile", ("postpaid", "prepaid", "recharge", "mobile", "sim")),
        ("water", ("water",)),
    ):
        if any(k in low for k in keywords):
            fields["bill_type"] = btype
            break

    return fields


_CHAT_APPS = [
    (r"\bsnapchat\b|new\s*snap|now\s*snap|newshap|send\s*a\s*chat", "snapchat"),
    (r"\bwhatsapp\b|type\s*a\s*message|end-to-end\s*encrypted", "whatsapp"),
    (r"\btelegram\b|forwarded\s*from", "telegram"),
    (r"\binstagram\b", "instagram"),
    (r"\bfacebook\b|\bmessenger\b|friend\s*requests?", "facebook"),
    (r"\bdiscord\b", "discord"),
    (r"\bslack\b", "slack"),
]


def extract_chatapp_fields(text: str, file_path: str | Path | None = None) -> dict[str, Any]:
    """Extract app name and date from chat app OCR text."""
    fields: dict[str, Any] = {"date": extract_date(text, file_path)}
    low = text.lower()

    for pat, app in _CHAT_APPS:
        if re.search(pat, low):
            fields["app"] = app
            break

    return fields


def extract_fields(label: str, text: str, file_path: str | Path | None = None) -> dict[str, Any]:
    """Dispatch field extraction based on predicted category label."""
    if label == "movie":
        return extract_movie_fields(text, file_path)
    if label == "ticket":
        return extract_ticket_fields(text, file_path)
    if label == "utility":
        return extract_utility_fields(text, file_path)
    if label == "chatapp":
        return extract_chatapp_fields(text, file_path)
    return {"date": extract_date(text, file_path)}

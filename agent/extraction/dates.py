"""Bounded calendar resolution against thread.now in Asia/Kolkata."""

import re
from dataclasses import dataclass, field
from datetime import date as Date
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from agent.extraction.normalize import clauses, denukta, mask_regs, norm_text

IST = ZoneInfo("Asia/Kolkata")
NEGATION_WINDOW_CHARS = 28

# fmt: off
WEEKDAYS: dict[str, int] = {
    "monday": 0, "mon": 0, "somwar": 0, "सोमवार": 0,
    "tuesday": 1, "tue": 1, "tues": 1, "mangalwar": 1, "मंगलवार": 1,
    "wednesday": 2, "wed": 2, "budhwar": 2, "बुधवार": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "guruwar": 3, "गुरुवार": 3, "बृहस्पतिवार": 3,
    "friday": 4, "fri": 4, "shukrawar": 4, "शुक्रवार": 4,
    "saturday": 5, "sat": 5, "shanivar": 5, "शनिवार": 5, "weekend": 5, "वीकेंड": 5,
    "sunday": 6, "sun": 6, "ravivar": 6, "इतवार": 6, "रविवार": 6,
}
WINDOW_WORDS: dict[str, str] = {
    "morning": "morning", "subah": "morning", "savere": "morning", "सुबह": "morning",
    "सवेरे": "morning", "am": "morning", "forenoon": "morning",
    "afternoon": "afternoon", "dopahar": "afternoon", "dopeher": "afternoon", "दोपहर": "afternoon",
    "noon": "afternoon",
    "evening": "evening", "shaam": "evening", "sham": "evening", "शाम": "evening", "evng": "evening",
}
RELATIVE_DAYS: dict[str, int] = {
    "today": 0, "aaj": 0, "आज": 0, "tonight": 0,
    "tomorrow": 1, "tmrw": 1, "tmw": 1, "kal": 1, "कल": 1,
    "parso": 2, "parsoon": 2, "परसों": 2,
}
MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10,
    "nov": 11, "november": 11, "dec": 12, "december": 12,
}
# fmt: on

NEGATION_RE = re.compile(
    r"\bnahi\b|\bnahin\b|नहीं|\bnot\b|\bno\b|\bcan't\b|\bcannot\b|\bwon't\b|\bmushkil\b"
    r"|\bband\b|बंद|\bclosed\b|\bskip\b"
)
REQUEST_CLAUSE_RE = re.compile(
    r"\bkar\w*\s?(?:do|de|dena|dijiye|deejiye|sakte|sakti)\b|\bshift\b|\bchange\b|\breschedule\b"
    r"|\bmove\b|\binstead\b|\bjagah\b|\brakh\s?(?:do|de)\b|\bmake it\b|\blet'?s do\b|\bactually\b"
    r"|\bbadal\b|कर\s?(?:दो|दीजिए|देना)|रख\s?दो"
)
EXISTING_CLAUSE_RE = re.compile(
    r"\bbooked\b|\bbook ho\b|बुक|\bslot tha\b|\bka tha\b|\bki thi\b|\bservice (?:hai|tha|thi)\b|\bwala\b"
)

ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DAY_MONTH_RE = re.compile(r"\b(\d{1,2})\s*(?:st|nd|rd|th)?[\s\-/]*(" + "|".join(MONTHS) + r")\b")
MONTH_DAY_RE = re.compile(r"\b(" + "|".join(MONTHS) + r")[\s\-/]*(\d{1,2})\b")
ORDINAL_DOM_RE = re.compile(r"\b(\d{1,2})\s*(?:st|nd|rd|th)\b")
MARKED_DOM_RE = re.compile(r"\b(\d{1,2})\s*(?:ko\b|tareekh|tarikh|को\b|तारीख)")
BARE_NUM_RE = re.compile(r"(?<![\d.,/])\b(\d{1,2})\b(?![\d.,/])")
WORD_RE = re.compile(r"[\u0900-\u097f]+|[^\W\d_]+")
CLOCK_RE = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje|बजे|o'clock)\b")
NEXT_RE = re.compile(r"\bnext\b|\bagle\b|\bagli\b|अगले|अगली")
# Numbers that are money, counts or a clock reading are never a day of the month.
NOT_A_DATE_RE = re.compile(
    r"(?:rs\.?|₹|inr)\s*\d+|\b\d{1,2}\s*-?\s*(?:am|pm|baje|बजे|k\b|km|kms|lakh|lac|hazaar|hajar|hazar"
    r"|rupee|rupay|seater|%|o'clock|ghante|ghanta|din|days|hafte|saal|mahine|minutes|mins|phase)"
    r"|\b(?:around|about|by|at|karib|lagbhag|after|phase)\s+\d{1,2}\b(?!\s*(?:st|nd|rd|th|ko|jan))"
    r"|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:phase|cross|main road|floor|sector|lane|फेज|क्रॉस"
    r"|block(?!\s+(?:kar\w*|it|(?:the|a|my|this)\s+slot)\b))(?!\w)"
)


@dataclass(frozen=True)
class SlotRequest:
    """A customer's scheduling ask; a complete slot needs both halves."""

    date: Date | None = None
    window: str | None = None
    # Only resolve_requested_slot sets this: it reads the customer's own words, nothing else.
    consented: bool = False
    date_source: tuple[int, str] | None = field(default=None, compare=False)
    window_source: tuple[int, str] | None = field(default=None, compare=False)

    @property
    def complete(self) -> bool:
        return self.date is not None and self.window is not None


def thread_today(now: datetime) -> Date:
    return now.astimezone(IST).date()


def next_weekday(reference: Date, weekday: int) -> Date:
    """The next occurrence strictly after the reference day."""
    return reference + timedelta(days=((weekday - reference.weekday()) % 7) or 7)


def _negated_at(text: str, end: int) -> bool:
    return bool(NEGATION_RE.search(text[end : end + NEGATION_WINDOW_CHARS]))


def _day_of_month(day: int, today: Date) -> Date | None:
    for offset in (0, 1):
        year_carry, month_index = divmod(today.month - 1 + offset, 12)
        try:
            candidate = Date(today.year + year_carry, month_index + 1, day)
        except ValueError:
            continue
        if candidate >= today:
            return candidate
    return None


def _date_hits(text: str, today: Date) -> list[tuple[int, int, int, Date]]:
    """(tier, position, end, date) for every date-like mention; higher tier is more explicit."""
    hits: list[tuple[int, int, int, Date]] = []
    for m in ISO_DATE_RE.finditer(text):
        value = _safe_date(*map(int, m.groups()))
        if value:
            hits.append((4, m.start(), m.end(), value))
    for m in DAY_MONTH_RE.finditer(text):
        day, month = int(m.group(1)), MONTHS[m.group(2)]
        year = today.year + (1 if month < today.month else 0)
        with_year = _safe_date(year, month, day)
        if with_year:
            hits.append((4, m.start(), m.end(), with_year))
    for m in MONTH_DAY_RE.finditer(text):
        month, day = MONTHS[m.group(1)], int(m.group(2))
        year = today.year + (1 if month < today.month else 0)
        with_year = _safe_date(year, month, day)
        if with_year:
            hits.append((4, m.start(), m.end(), with_year))
    masked = ISO_DATE_RE.sub(lambda m: " " * len(m.group(0)), text)
    masked = NOT_A_DATE_RE.sub(lambda m: " " * len(m.group(0)), masked)
    for pattern in (ORDINAL_DOM_RE, MARKED_DOM_RE):
        for m in pattern.finditer(masked):
            resolved = _day_of_month(int(m.group(1)), today)
            if resolved:
                hits.append((3, m.start(), m.end(), resolved))
    for m in WORD_RE.finditer(text):
        word = m.group(0)
        if word in RELATIVE_DAYS:
            hits.append((2, m.start(), m.end(), today + timedelta(days=RELATIVE_DAYS[word])))
        elif word in WEEKDAYS:
            hits.append((1, m.start(), m.end(), next_weekday(today, WEEKDAYS[word])))
    for m in BARE_NUM_RE.finditer(masked):
        resolved = _day_of_month(int(m.group(1)), today)
        if resolved:
            hits.append((0, m.start(), m.end(), resolved))
    return sorted(hits, key=lambda h: (h[0], h[1]))


def _safe_date(year: int, month: int, day: int) -> Date | None:
    try:
        return Date(year, month, day)
    except ValueError:
        return None


def _collect_rejections(text: str, today: Date, rejected: set[Date]) -> None:
    for _, _, end, value in _date_hits(text, today):
        if _negated_at(text, end):
            rejected.add(value)


def _pick_date(text: str, today: Date, rejected: set[Date]) -> Date | None:
    hits = _date_hits(text, today)
    scheduling = bool(REQUEST_CLAUSE_RE.search(text)) or _pick_window(text) is not None
    kept = []
    for tier, start, end, value in hits:
        if tier == 0 and not scheduling:
            continue
        if _negated_at(text, end):
            rejected.add(value)
        else:
            kept.append((tier, start, value))
    if not kept:
        return None
    top_tier = max(tier for tier, _, _ in kept)
    _, _, value = max((h for h in kept if h[0] == top_tier), key=lambda h: h[1])
    # "next Friday" after this Friday was turned down means the week after.
    if top_tier == 1 and NEXT_RE.search(text) and value in rejected:
        value += timedelta(days=7)
    return value


def _pick_window(text: str) -> str | None:
    hits: list[tuple[int, str]] = []
    for m in WORD_RE.finditer(text):
        if m.group(0) in WINDOW_WORDS:
            hits.append((m.start(), WINDOW_WORDS[m.group(0)]))
    for m in CLOCK_RE.finditer(text):
        hour = int(m.group(1))
        if m.group(3) == "pm" and hour < 12:
            hour += 12
        hits.append((m.start(), "morning" if hour < 12 else ("afternoon" if hour < 16 else "evening")))
    kept = [(pos, win) for pos, win in hits if not _negated_at(text, pos + 1)]
    return max(kept, key=lambda h: h[0])[1] if kept else None


def resolve_requested_slot(texts: list[str], now: datetime) -> SlotRequest:
    """Fold customer turns chronologically; the last concrete ask supersedes earlier ones."""
    today = thread_today(now)
    current = SlotRequest()
    rejected: set[Date] = set()
    for turn, raw in enumerate(texts):
        text = denukta(norm_text(mask_regs(raw)))
        parts = clauses(text)
        requests = [c for c in parts if REQUEST_CLAUSE_RE.search(c)]
        date_scope = requests or [c for c in parts if not EXISTING_CLAUSE_RE.search(c)] or parts
        for clause in parts:  # a turned-down day stays rejected even outside the request clause
            _collect_rejections(clause, today, rejected)
        found_date = None
        date_source = current.date_source
        for clause in date_scope:
            if value := _pick_date(clause, today, rejected):
                found_date = value
                date_source = (turn, clause)
        found_window = None
        window_source = current.window_source
        for clause in parts:
            if window := _pick_window(clause):
                found_window = window
                window_source = (turn, clause)
        if found_date or found_window:
            current = SlotRequest(
                date=found_date or current.date,
                window=found_window or current.window,
                consented=True,
                date_source=date_source,
                window_source=window_source,
            )
    return current


DEMAND_CLAUSE_RE = re.compile(
    r"\bchahiye\b|चाहिए|jaana hai|जाना है|bhejna hai|भेजना है|\bpakka\b|\bjaldi\b|जल्दी|ho jaye"
    r"|हो जाए|kar do\b|kar dena\b|kar dijiye\b|कर दो|कर दीजिए|bhej do|भेज दो|karwa do|\burgent\b"
    r"|turant|तुरंत|aaj hi|आज ही|today itself|\basap\b|tab tak|\bby then\b|मिल जानी चाहिए"
    r"|\bchahta\b|\bchahti\b|मिल जाए|\bmil jaye\b|\bmilni chahiye\b|\bneed\b|\bchaahiye\b"
)
NO_HURRY_CLAUSE_RE = re.compile(r"jaldi nahi|जल्दी नहीं|koi jaldi|कोई जल्दी|no (?:rush|hurry)")


def resolve_deadline(texts: list[str], now: datetime) -> Date | None:
    """The date the customer says they need something by, outside any slot request."""
    today = thread_today(now)
    latest: Date | None = None
    for raw in texts:
        text = denukta(norm_text(mask_regs(raw)))
        if NO_HURRY_CLAUSE_RE.search(text) or not DEMAND_CLAUSE_RE.search(text):
            continue
        for clause in clauses(text):
            found = _pick_date(clause, today, set())
            if found and found >= today:
                latest = found if latest is None else min(latest, found)
    return latest

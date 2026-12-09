"""Offset-preserving analysis text and typed spans that protect numbers from the date rules.

Every rule reads `Analysed.text`; `Analysed` remembers which raw character each analysed
character came from, so an evidence quote can always be cut from the untouched message.
"""

import re
import unicodedata
from bisect import bisect_right
from dataclasses import dataclass
from enum import StrEnum

# Indic and fullwidth digit blocks fold to ASCII so one numeric rule covers every script.
_DIGIT_MAP = {0xFF10 + i: ord("0") + i for i in range(10)}
for _base in (0x0660, 0x06F0, 0x0966, 0x09E6, 0x0A66, 0x0AE6, 0x0B66, 0x0BE6, 0x0C66, 0x0CE6, 0x0D66, 0x0E50):
    _DIGIT_MAP.update({_base + i: ord("0") + i for i in range(10)})

NUKTA = "़"
_DROPPED = {NUKTA, "​", "‌", "‍", "⁠", "﻿", "­"}


@dataclass(frozen=True)
class Analysed:
    """A lowercased, digit-folded view of one message that can still point back at the raw text."""

    raw: str
    text: str
    origin: tuple[int, ...]
    ends: tuple[int, ...]

    def raw_span(self, start: int, end: int) -> tuple[int, int]:
        """Map an analysed half-open range onto the raw string, trimming surrounding whitespace."""
        start = max(0, min(start, len(self.text)))
        end = max(start, min(end, len(self.text)))
        lo = self.origin[start]
        hi = self.ends[end - 1] if end > start else lo
        while hi > lo and self.raw[hi - 1].isspace():
            hi -= 1
        while lo < hi and self.raw[lo].isspace():
            lo += 1
        return lo, hi

    def quote(self, start: int, end: int) -> str:
        lo, hi = self.raw_span(start, end)
        return self.raw[lo:hi]


def analyse(raw: str) -> Analysed:
    """Fold case, Unicode compatibility forms, Indic digits, nuktas and whitespace runs."""
    chars: list[str] = []
    origin: list[int] = []
    ends: list[int] = []
    pending_space: tuple[int, int] | None = None

    # Normalise a base and its combining marks together and map every expanded character
    # back to that whole original segment.
    boundaries = [i for i, c in enumerate(raw) if not unicodedata.category(c).startswith("M") or i == 0]
    boundaries.append(len(raw))
    for index, end in zip(boundaries, boundaries[1:], strict=False):
        segment = raw[index:end]
        if segment.isspace():
            if chars:
                pending_space = (index if pending_space is None else pending_space[0], end)
            continue
        folded = unicodedata.normalize("NFKC", segment).translate(_DIGIT_MAP).casefold()
        folded = "".join(c for c in folded if c not in _DROPPED)
        if not folded:
            continue
        if pending_space:
            chars.append(" ")
            origin.append(pending_space[0])
            ends.append(pending_space[1])
            pending_space = None
        chars.extend(folded)
        origin.extend([index] * len(folded))
        ends.extend([end] * len(folded))
    return Analysed(raw=raw, text="".join(chars), origin=(*origin, len(raw)), ends=tuple(ends))


def fold(value: str) -> str:
    """The analysis view of a short string, for comparing a candidate against message text."""
    return analyse(value).text


class SpanKind(StrEnum):
    """What a run of characters is about, so a later rule can refuse to reinterpret it."""

    REGISTRATION = "registration"
    PHONE = "phone"
    MONEY = "money"
    DISTANCE = "distance"
    CLOCK = "clock"
    DURATION = "duration"
    QUANTITY = "quantity"
    ADDRESS = "address"
    REFERENCE = "reference"


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    kind: SpanKind


# Written on the analysis view: already lowercase, ASCII digits, single spaces.
REGISTRATION_RE = re.compile(r"\b([a-z]{2})[ \-]?(\d{1,2})[ \-]?([a-z]{1,3})[ \-]?(\d{1,4})\b")
_PATTERNS: tuple[tuple[SpanKind, re.Pattern[str]], ...] = (
    (
        SpanKind.PHONE,
        re.compile(
            r"(?<![\d\-])(?:\+ ?)?(?:91[ \-]?)?[6-9](?:[ \-]?\d){9}(?!\d)"
            r"|(?<![\d\-])\+ ?\d(?:[ \-]?\d){6,14}(?!\d)"
        ),
    ),
    (
        SpanKind.MONEY,
        re.compile(
            r"(?:rs\.?|₹|inr|rupees?|rupay[ae]?|रु\.?|रुपये|रुपए)\s?\d[\d,.]*(?:\s?(?:k|lakh|lac|lakhs"
            r"|hazaar|hajar|hazar|crore|लाख|हजार|हजार|करोड)\b)?"
            r"|\b\d[\d,.]*\s?(?:rs\.?|₹|inr|rupees?|rupay[ae]?|रुपये|रुपए|lakh|lac|lakhs|hazaar|hajar"
            r"|hazar|crore|लाख|हजार|हजार|करोड)\b"
        ),
    ),
    (
        SpanKind.DISTANCE,
        re.compile(r"\b\d[\d,.]*\s?(?:km|kms|kilometer|kilometre|kilometres|kilometers|किमी|किलोमीटर)\b"),
    ),
    (
        SpanKind.CLOCK,
        re.compile(
            r"\b\d{1,2}(?:[:.]\d{2})?\s?(?:a\.?m\.?|p\.?m\.?|baje|बजे|o'?clock|बजकर)\b"
            r"|\b(?:around|about|at|by|after|before|karib|kareeb|lagbhag|takriban|taqriban|करीब|लगभग)\s\d{1,2}(?!\s?"
            r"(?:st|nd|rd|th|ko\b|tarikh|tareekh|को|तारीख|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))\b"
            r"|\b(?:saadhe|sadhe|sade|साढे|सवा|sawa|paune|पौने)\s\S{1,12}"
        ),
    ),
    (
        SpanKind.DURATION,
        re.compile(
            r"\b\d[\d,.]*\s?(?:min|mins|minute|minutes|hour|hours|hr|hrs|ghante|ghanta|घंटे|घंटा|मिनट"
            r"|day|days|din|दिन|week|weeks|hafte|hafta|हफ्ते|हफ्ता|सप्ताह|month|months|mahine|mahina"
            r"|महीने|महीना|year|years|saal|साल|वर्ष|baar|बार|times?)\b"
        ),
    ),
    (
        SpanKind.QUANTITY,
        re.compile(
            r"\b\d[\d,.]*[ -]?(?:%|percent|प्रतिशत|seater|सीटर|litre|liter|litres|liters|ltr|लीटर"
            r"|bhp|cc|kmpl|degree|degrees|डिग्री|star|stars|year warranty)\b"
            r"|\b\d{1,2}\s?(?:x|×)\s?\d{1,2}\b"
        ),
    ),
    (
        SpanKind.ADDRESS,
        re.compile(
            r"\b(?:no\.?|number|नं\.?|नंबर|h\.?no\.?|flat|house|plot|door|shop|gate|tower|wing|block)\s?"
            r"[#]?\s?\d{1,4}[a-z]?\b"
            r"|\b\d{1,3}(?:st|nd|rd|th)?\s(?:phase|cross|main road|road|floor|sector|lane|stage"
            r"|layout|ward|street|avenue|colony|nagar|फेज|क्रॉस|मंजिल|सेक्टर|नगर|मंज़िल|गली"
            # "20th block kar dijiye" is a booking request, not a city block.
            r"|block(?!\s+(?:kar\w*|it|me|(?:the|a|my|this)\s+slot)\b))\b"
            r"|\b(?:phase|cross|main road|floor|sector|stage|pin ?code|pincode|फेज|क्रॉस)\s"
            r"[#]?\s?\d{1,6}\b"
        ),
    ),
    (
        SpanKind.REFERENCE,
        re.compile(
            r"\b(?:invoice|bill|receipt|ro|jobcard|job card|estimate|quote|quotation|ref|reference|order"
            r"|txn|transaction|utr|upi|policy|claim|chassis|vin|engine no|otp|बिल|चालान|रसीद)\s?"
            r"(?:no\.?|number|नं\.?|#|id)?\s?[:#-]?\s?[a-z]{0,4}[-/]?\d[\d a-z/-]{2,18}\b"
        ),
    ),
)


def protected_spans(analysed: Analysed) -> tuple[Span, ...]:
    """Non-overlapping runs whose digits belong to something other than the calendar."""
    found: list[Span] = [
        Span(m.start(), m.end(), SpanKind.REGISTRATION) for m in REGISTRATION_RE.finditer(analysed.text)
    ]
    for kind, pattern in _PATTERNS:
        found += [Span(m.start(), m.end(), kind) for m in pattern.finditer(analysed.text)]
    return _merge(found)


def _merge(spans: list[Span]) -> tuple[Span, ...]:
    """Earliest start wins; at the same start the longest run wins; overlaps are absorbed."""
    kept: list[Span] = []
    for span in sorted(spans, key=lambda s: (s.start, -(s.end - s.start))):
        if kept and span.start < kept[-1].end:
            if span.end > kept[-1].end:
                kept[-1] = Span(kept[-1].start, span.end, kept[-1].kind)
            continue
        kept.append(span)
    return tuple(kept)


def blocked(
    spans: tuple[Span, ...], start: int, end: int, *, allow: frozenset[SpanKind] = frozenset()
) -> bool:
    """True when the range touches a protected span that the caller is not willing to read."""
    index = bisect_right([s.start for s in spans], start)
    for span in spans[max(0, index - 1) :]:
        if span.start >= end:
            break
        if span.end > start and span.kind not in allow:
            return True
    return False


def utf16_offsets(raw: str, start: int, end: int) -> tuple[int, int]:
    """Python code-point offsets as the UTF-16 code-unit offsets a browser String uses."""
    return _utf16_len(raw[:start]), _utf16_len(raw[:end])


def _utf16_len(value: str) -> int:
    return sum(2 if ord(char) > 0xFFFF else 1 for char in value)

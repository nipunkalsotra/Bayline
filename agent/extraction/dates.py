"""Clause-level calendar reading against thread.now in Asia/Kolkata.

Every candidate carries the offsets it was found at, and no candidate is taken from a stretch
of text that the span layer already explained as a phone, address, price, distance or reference.
"""

import re
from dataclasses import dataclass, replace
from datetime import date as Date
from datetime import datetime, timedelta

from agent.extraction.evidence import IST, Clause
from agent.extraction.spans import Span, SpanKind, blocked

# fmt: off
WEEKDAYS: dict[str, int] = {
    "monday": 0, "mon": 0, "somwar": 0, "somvar": 0, "somvaar": 0, "somwaar": 0, "सोमवार": 0,
    "tuesday": 1, "tue": 1, "tues": 1, "mangalwar": 1, "mangalvar": 1, "मंगलवार": 1,
    "wednesday": 2, "wed": 2, "budhwar": 2, "budhvar": 2, "बुधवार": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "guruwar": 3, "guruvar": 3, "guruwaar": 3,
    "brihaspativar": 3, "गुरुवार": 3, "बृहस्पतिवार": 3,
    "friday": 4, "fri": 4, "shukrawar": 4, "shukravar": 4, "शुक्रवार": 4,
    "saturday": 5, "sat": 5, "shanivar": 5, "shaniwar": 5, "शनिवार": 5, "weekend": 5, "वीकेंड": 5,
    "sunday": 6, "sun": 6, "ravivar": 6, "raviwar": 6, "itwar": 6, "इतवार": 6, "रविवार": 6,
}
WINDOW_WORDS: dict[str, str] = {
    "morning": "morning", "subah": "morning", "sube": "morning", "savere": "morning",
    "sawere": "morning", "सुबह": "morning", "सवेरे": "morning",
    "forenoon": "morning", "सुबहा": "morning",
    "afternoon": "afternoon", "dopahar": "afternoon", "dopeher": "afternoon", "dopahr": "afternoon",
    "दोपहर": "afternoon", "noon": "afternoon", "midday": "afternoon", "lunchtime": "afternoon",
    "evening": "evening", "shaam": "evening", "sham": "evening", "शाम": "evening",
    "evng": "evening", "eve": "evening", "संध्या": "evening",
}
RELATIVE_DAYS: dict[str, int] = {
    "today": 0, "aaj": 0, "आज": 0, "tonight": 0,
    "tomorrow": 1, "tmrw": 1, "tmw": 1, "kal": 1, "कल": 1, "kl": 1,
    "parso": 2, "parsoon": 2, "parson": 2, "परसों": 2, "परसो": 2,
}
MONTHS = {
    "jan": 1, "january": 1, "जनवरी": 1, "feb": 2, "february": 2, "फरवरी": 2,
    "mar": 3, "march": 3, "मार्च": 3, "apr": 4, "april": 4, "अप्रैल": 4, "may": 5, "मई": 5,
    "jun": 6, "june": 6, "जून": 6, "jul": 7, "july": 7, "जुलाई": 7,
    "aug": 8, "august": 8, "अगस्त": 8, "sep": 9, "sept": 9, "september": 9, "सितंबर": 9,
    "oct": 10, "october": 10, "अक्टूबर": 10, "nov": 11, "november": 11, "नवंबर": 11,
    "dec": 12, "december": 12, "दिसंबर": 12,
}
_ENGLISH_UNITS = """zero0 one1 two2 three3 four4 five5 six6 seven7 eight8 nine9 ten10 eleven11
twelve12 thirteen13 fourteen14 fifteen15 sixteen16 seventeen17 eighteen18 nineteen19 twenty20
thirty30 first1 second2 third3 fourth4 fifth5 sixth6 seventh7 eighth8 ninth9 tenth10
eleventh11 twelfth12 thirteenth13 fourteenth14 fifteenth15 sixteenth16 seventeenth17
eighteenth18 nineteenth19 twentieth20 thirtieth30"""
_HINDI_UNITS = """एक1 दो2 तीन3 चार4 पांच5 पाँच5 छह6 छः6 सात7 आठ8 नौ9 दस10 ग्यारह11 बारह12 तेरह13
चौदह14 पंद्रह15 पन्द्रह15 सोलह16 सत्रह17 अठारह18 उन्नीस19 बीस20 इक्कीस21 बाईस22 तेईस23 चौबीस24
पच्चीस25 छब्बीस26 सत्ताईस27 अट्ठाईस28 अठाईस28 उनतीस29 तीस30 इकतीस31
ek1 do2 teen3 char4 chaar5 panch5 paanch5 chhah6 chhe6 saat7 aath8 nau9 das10 gyarah11 barah12
terah13 chaudah14 pandrah15 pandra15 solah16 satrah17 atharah18 unnis19 bees20 bis20 ikkis21
bais22 teis23 chaubis24 pachchis25 chhabbis26 sattais27 atthais28 untis29 tees30 ikattis31
daas10 gyaaraah11 baaraah12 teraah13 chaudaah14 pandhra15 pandraah15 solaah16 satraah17
attharah18 atharaah18 unnees19 bees20 ikkees21 ekkis21 baees22 teees23 chaubees24 pachchees25
chhabbees26 sattaees27 atthaees28 untees29 teees30 ikattees31"""
_HINDI_TENS = """बत्तीस32 तैंतीस33 चौंतीस34 पैंतीस35 छत्तीस36 सैंतीस37 अड़तीस38 उनतालीस39 चालीस40
इकतालीस41 बयालीस42 तैंतालीस43 चवालीस44 पैंतालीस45 छियालीस46 सैंतालीस47 अड़तालीस48 उनचास49 पचास50
इक्यावन51 बावन52 तिरेपन53 चौवन54 पचपन55 छप्पन56 सत्तावन57 अट्ठावन58 उनसठ59 साठ60 इकसठ61 बासठ62
तिरेसठ63 चौंसठ64 पैंसठ65 छियासठ66 सड़सठ67 अड़सठ68 उनहत्तर69 सत्तर70 इकहत्तर71 बहत्तर72 तिहत्तर73
चौहत्तर74 पचहत्तर75 छिहत्तर76 सतहत्तर77 अठहत्तर78 उनासी79 अस्सी80 इक्यासी81 बयासी82 तिरासी83
चौरासी84 पचासी85 छियासी86 सत्तासी87 अठासी88 नवासी89 नब्बे90 इक्यानबे91 बानबे92 तिरानबे93
चौरानबे94 पंचानबे95 छियानबे96 सत्तानबे97 अट्ठानबे98 निन्यानवे99 निन्यानबे99
battis32 taintis33 chauntis34 paintis35 chhattis36 saintis37 adtis38 untalis39 chalis40
iktalis41 bayalis42 taintalis43 chawalis44 paintalis45 chhiyalis46 saintalis47 adtalis48
unchas49 pachas50 ikyavan51 bavan52 tirepan53 chauvan54 pachpan55 chhappan56 sattavan57
atthavan58 unsath59 saath60 iksath61 basath62 tiresath63 chaunsath64 painsath65 chhiyasath66
sadsath67 adsath68 unhattar69 sattar70 ikhattar71 bahattar72 tihattar73 chauhattar74
pachhattar75 chhihattar76 sathattar77 athhattar78 unasi79 assi80 ikyasi81 bayasi82 tirasi83
chaurasi84 pachasi85 chhiyasi86 sattasi87 athasi88 navasi89 nabbe90 ikyanbe91 banbe92
tiranbe93 chauranbe94 panchanbe95 chhiyanbe96 sattanbe97 atthanbe98 ninyanbe99"""
# fmt: on
NUMBER_WORDS: dict[str, int] = {}
for _group in (_ENGLISH_UNITS, _HINDI_UNITS, _HINDI_TENS):
    for _token in _group.split():
        _word, _digits = re.match(r"(\D+)(\d+)", _token).groups()
        NUMBER_WORDS.setdefault(_word, int(_digits))
ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_MONTH = "(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + ")"
_MONTH_END = r"(?![A-Za-z\u0900-\u097f])"
_DAY = r"(?:\d{1,2}(?:st|nd|rd|th)?|[a-z]+|[\u0900-\u097f]+)"
_YEAR = r"(?:[ \-/]+(?P<year>\d{4})\b)?"
DAY_MONTH_RE = re.compile(
    r"(?<![A-Za-z\u0900-\u097f\d])(?P<day>" + _DAY + r")[ \-/]+(?P<month>" + _MONTH + ")" + _MONTH_END + _YEAR
)
MONTH_DAY_RE = re.compile(
    r"(?<![A-Za-z\u0900-\u097f])(?P<month>"
    + _MONTH
    + ")"
    + _MONTH_END
    + r"[ \-/]+(?P<day>"
    + _DAY
    + r")(?![A-Za-z\u0900-\u097f\d])"
    + _YEAR
)
NUMERIC_DMY_RE = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})(?:[/.\-](\d{2,4}))?\b")
ORDINAL_DOM_RE = re.compile(r"\b(\d{1,2})\s*(?:st|nd|rd|th)\b")
MARKED_DOM_RE = re.compile(r"\b(\d{1,2})\s*(?:ko\b|tareekh|tarikh|tarik|को|तारीख|तारिख)")
WEEKDAY_DOM_RE = re.compile(
    rf"(?<!\w)(?:{'|'.join(sorted(WEEKDAYS, key=len, reverse=True))})\s+(\d{{1,2}})"
    r"(?!\d|\s*(?:[:.]\d|[ap]\.?m\b|baje\b|बजे|o'?clock\b))"
)
# [^\W\d_] drops Devanagari vowel signs, so the class is spelled out instead.
WORD_DOM_RE = re.compile(r"([\u0900-\u097fA-Za-z]+)\s*(?:ko\b|tareekh|tarikh|tarik|को|तारीख|तारिख)")
# English ordinal words name a day of the month on their own: "book it on the fifteenth".
WORD_ORDINAL_RE = re.compile(
    r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth"
    r"|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth"
    r"|thirtieth)\b"
)
# A digit inside a hyphenated date, plate or code is never a bare day of the month.
BARE_NUM_RE = re.compile(r"(?<![\d.,/:\-])\b(\d{1,2})\b(?![\d.,/:\-])")
WORD_RE = re.compile(r"[ऀ-ॿ]+|[^\W\d_]+")
CLOCK_RE = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?|baje|बजे|o'?clock)\b")
SPOKEN_CLOCK_RE = re.compile(r"\b(saadhe|sadhe|sade|साढे|साढे|sawa|सवा|paune|पौने)\s+(\S{1,14}?)\b")
NEXT_RE = re.compile(r"\bnext\b|\bagl[ei]\b|अगल[ेी]\b|\baane wal[ei]\b|\bfollowing\b")
THIS_WEEK_RE = re.compile(
    r"\bis haft[ae]\b|\bisi haft[ae]\b|इस हफ्ते|इसी हफ्ते|\bthis week\b|\bis week\b|\bthis coming\b"
)
# "Good morning" is a greeting, not a time of day the customer is asking for.
GREETING_RE = re.compile(r"\b(?:good|gud|very good)\s+(?:morning|afternoon|evening|eve)\b")
CARRY_WINDOW_RE = re.compile(
    r"\bsame time\b|\bsame slot\b|\busi (?:time|samay|slot)\b|\bwahi (?:time|samay|slot)\b"
    r"|उसी (?:समय|टाइम|स्लॉट)|वही (?:समय|टाइम)|\bsame hi time\b|\bsamay wahi\b"
)
# Dates may never be read out of these: the digits already mean something else.
_DATE_BLOCKERS = frozenset(SpanKind) - {SpanKind.CLOCK}


@dataclass(frozen=True)
class DateHit:
    """A calendar date the clause names, with how explicit the wording was."""

    value: Date
    tier: int  # 4 explicit date, 3 day-of-month, 2 relative day, 1 weekday, 0 bare number
    start: int
    end: int
    negated: bool = False
    historical: bool = False


@dataclass(frozen=True)
class WindowHit:
    value: str
    start: int
    end: int
    from_clock: bool = False
    negated: bool = False


def thread_today(now: datetime) -> Date:
    return now.astimezone(IST).date()


def next_weekday(reference: Date, weekday: int) -> Date:
    """The next occurrence strictly after the reference day."""
    return reference + timedelta(days=((weekday - reference.weekday()) % 7) or 7)


def previous_weekday(reference: Date, weekday: int) -> Date:
    return reference - timedelta(days=((reference.weekday() - weekday) % 7) or 7)


def word_number(word: str) -> int | None:
    return NUMBER_WORDS.get(word)


def _day_of_month(day: int, today: Date, *, backwards: bool) -> Date | None:
    """The nearest matching day of the month, looking forward unless the clause is in the past."""
    steps = (0, -1) if backwards else (0, 1)
    for offset in steps:
        year_carry, month_index = divmod(today.month - 1 + offset, 12)
        candidate = _safe_date(today.year + year_carry, month_index + 1, day)
        if candidate is None:
            continue
        if (candidate <= today) if backwards else (candidate >= today):
            return candidate
    return None


def _safe_date(year: int, month: int, day: int) -> Date | None:
    try:
        return Date(year, month, day)
    except ValueError:
        return None


def date_hits(
    clause: Clause,
    spans: tuple[Span, ...],
    today: Date,
    *,
    allow_bare: bool = False,
    include_today_weekday: bool = False,
) -> list[DateHit]:
    """Every date the clause could be naming, in increasing explicitness then position.

    Negation and tense are decided for each mention separately: dictated speech runs several
    statements together, so one "nahi" at the end must not rewrite the whole turn.
    """
    text = clause.text
    base = clause.start
    hits: list[DateHit] = []
    explicit: list[tuple[int, int]] = []

    def add(tier: int, start: int, end: int, resolve) -> None:
        if tier < 4 and any(lo < end and start < hi for lo, hi in explicit):
            return
        if blocked(spans, base + start, base + end):
            return
        backwards = clause.historical(start, end)
        value = resolve(backwards)
        if value is None:
            return
        hits.append(DateHit(value, tier, base + start, base + end, clause.negated(start, end), backwards))

    for match in ISO_DATE_RE.finditer(text):
        explicit.append(match.span())
        year, month, day = (int(part) for part in match.groups())
        add(4, match.start(), match.end(), lambda _b, y=year, m=month, d=day: _safe_date(y, m, d))
    for pattern in (DAY_MONTH_RE, MONTH_DAY_RE):
        for match in pattern.finditer(text):
            day_token, year_token = match.group("day", "year")
            numeral = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?", day_token)
            day = int(numeral.group(1)) if numeral else word_number(day_token)
            if day is None:
                continue
            month = MONTHS[match.group("month")]
            year = int(year_token) if year_token else today.year + (month < today.month)
            explicit.append(match.span())
            add(4, match.start(), match.end(), lambda _b, y=year, m=month, d=day: _safe_date(y, m, d))
    for match in NUMERIC_DMY_RE.finditer(text):
        if any(lo < match.end() and match.start() < hi for lo, hi in explicit):
            continue
        explicit.append(match.span())
        day, month = int(match.group(1)), int(match.group(2))
        raw_year = int(match.group(3) or 0)
        if raw_year:
            year = 2000 + raw_year if raw_year < 100 else raw_year
        else:
            year = today.year + (month < today.month)
        add(4, match.start(), match.end(), lambda _b, y=year, m=month, d=day: _safe_date(y, m, d))
    for pattern in (ORDINAL_DOM_RE, MARKED_DOM_RE, WEEKDAY_DOM_RE):
        for match in pattern.finditer(text):
            day = int(match.group(1))
            start = match.start(1) if pattern is WEEKDAY_DOM_RE else match.start()
            add(3, start, match.end(), lambda b, d=day: _day_of_month(d, today, backwards=b))
    for pattern in (WORD_DOM_RE, WORD_ORDINAL_RE):
        for match in pattern.finditer(text):
            day = word_number(match.group(1))
            if day is not None and 1 <= day <= 31:
                add(3, match.start(), match.end(), lambda b, d=day: _day_of_month(d, today, backwards=b))
    for match in WORD_RE.finditer(text):
        word = match.group(0)
        if word in RELATIVE_DAYS:
            step = RELATIVE_DAYS[word]
            add(2, match.start(), match.end(), lambda b, n=step: today + timedelta(days=-n if b else n))
        elif word in WEEKDAYS:
            weekday = WEEKDAYS[word]
            if include_today_weekday and weekday == today.weekday() and not NEXT_RE.search(text):
                add(
                    1,
                    match.start(),
                    match.end(),
                    lambda b, w=weekday: previous_weekday(today, w) if b else today,
                )
            else:
                add(
                    1,
                    match.start(),
                    match.end(),
                    lambda b, w=weekday: previous_weekday(today, w) if b else next_weekday(today, w),
                )
    if allow_bare:
        for match in BARE_NUM_RE.finditer(text):
            day = int(match.group(1))
            add(0, match.start(), match.end(), lambda b, d=day: _day_of_month(d, today, backwards=b))
    return sorted(hits, key=lambda hit: (hit.tier, hit.start))


def shift_for_next_week(hit: DateHit, clause: Clause, held: Date | None) -> DateHit:
    """ "Next Friday" means the Friday after the one already in play, not the same one again."""
    if hit.tier != 1:
        return hit
    before = clause.text[: hit.start - clause.start].rstrip()
    if not any(not before[m.end() :].strip() for m in NEXT_RE.finditer(before)):
        return hit
    if held is not None and hit.value == held:
        return replace(hit, value=hit.value + timedelta(days=7))
    return hit


def window_hits(clause: Clause, spans: tuple[Span, ...]) -> list[WindowHit]:
    """Named windows and unambiguous clock readings, in text order."""
    text = clause.text
    base = clause.start
    hits: list[WindowHit] = []
    greetings = [(m.start(), m.end()) for m in GREETING_RE.finditer(text)]
    for match in WORD_RE.finditer(text):
        window = WINDOW_WORDS.get(match.group(0))
        if not window or any(lo <= match.start() < hi for lo, hi in greetings):
            continue
        if not blocked(spans, base + match.start(), base + match.end(), allow=_DATE_BLOCKERS):
            negated = clause.negated(match.start(), match.end())
            hits.append(WindowHit(window, base + match.start(), base + match.end(), False, negated))
    for match in CLOCK_RE.finditer(text):
        hour = int(match.group(1))
        marker = match.group(3).replace(".", "")
        minute = int(match.group(2) or 0)
        limits = (1, 12) if marker in ("am", "pm") else (0, 23)
        if not limits[0] <= hour <= limits[1] or minute > 59:
            continue
        if marker == "pm" and hour < 12:
            hour += 12
        if marker == "am" and hour == 12:
            hour = 0
        negated = clause.negated(match.start(), match.end())
        hits.append(
            WindowHit(_window_for_hour(hour), base + match.start(), base + match.end(), True, negated)
        )
    for match in SPOKEN_CLOCK_RE.finditer(text):
        hour = _spoken_hour(match.group(1), match.group(2))
        if hour is not None:
            negated = clause.negated(match.start(), match.end())
            hits.append(
                WindowHit(_window_for_hour(hour), base + match.start(), base + match.end(), True, negated)
            )
    return sorted(hits, key=lambda hit: hit.start)


def _window_for_hour(hour: int) -> str:
    if hour < 12:
        return "morning"
    return "afternoon" if hour < 16 else "evening"


def _spoken_hour(modifier: str, word: str) -> int | None:
    """ "saadhe das" is 10:30, "sawa teen" is 3:15, "paune paanch" is 4:45."""
    value = word_number(word) if not word.isdigit() else int(word)
    if value is None or not 1 <= value <= 12:
        return None
    hour = value - 1 if modifier in ("paune", "पौने") else value
    # A dictated hour without am/pm: workshop hours make 1-7 an afternoon or evening reading.
    return hour if hour >= 8 else hour + 12


def bare_numbers_allowed(text: str) -> bool:
    """A bare "21" is only a day of the month inside clearly calendar-shaped wording."""
    return bool(MARKED_DOM_RE.search(text) or ORDINAL_DOM_RE.search(text))

"""Typed evidence: who said a thing, when, whether they meant it, and where to quote it from.

Every later decision names the clause it rests on, so a ticket field can be traced back to a
verbatim slice of an untouched message instead of to a regular expression that happened to fire.
"""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date as Date
from datetime import datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from agent.contracts import Message
from agent.extraction.spans import Analysed, Span, analyse, protected_spans, utf16_offsets

IST = ZoneInfo("Asia/Kolkata")


class Authority(StrEnum):
    """Who the words belong to, which decides what they are allowed to authorise."""

    CUSTOMER = "customer"
    DEALER = "dealer"
    FORWARDED = "forwarded"


class Polarity(StrEnum):
    ASSERTED = "asserted"
    NEGATED = "negated"


class Temporal(StrEnum):
    CURRENT = "current"
    HISTORICAL = "historical"
    HYPOTHETICAL = "hypothetical"


class Strength(StrEnum):
    """Strong evidence can stand alone; weak evidence needs a second, independent clue."""

    STRONG = "strong"
    WEAK = "weak"


class Origin(StrEnum):
    RULE = "rule"
    MODEL = "model"
    LOOKUP = "lookup"


# Clause boundaries: sentence punctuation plus the contrastive connectives that separate
# a rejection from the replacement request ("Tuesday nahi, Thursday dopahar").
CLAUSE_BOUNDARY_RE = re.compile(
    r"[.!?;,\n।]+|\bbut\b|\blekin\b|\bmagar\b|\bhowever\b|\binstead of\b|\bwaise\b|\bbas\b"
    r"|\bisliye\b|\bso\b|\band\b|\baur\b|\bphir\b|\btoh\b|\btho\b|\bmatlab\b"
    r"|तो|और|इसलिए|लेकिन|मगर|फिर|मतलब"
)
# English negates at clause level ("Thursday morning is not possible"), while Hindi नहीं is
# pre-verbal and attaches to what is next to it, so the two classes get different reach.
CLAUSE_NEGATION_RE = re.compile(
    r"\bnot\b|\bno\b|\bn'?t\b|\bnever\b|\bcan'?t\b|\bcannot\b|\bwon'?t\b|\bdon'?t\b"
    r"|\bdoesn'?t\b|\bdidn'?t\b|\bisn'?t\b|\baren'?t\b|\bwithout\b|\bimpossible\b|\bunable\b"
    r"|\bfully booked\b|\bnot available\b|\bunavailable\b|\bclosed\b"
)
LOCAL_NEGATION_RE = re.compile(
    r"\bnahi+n?\b|\bnai\b|\bmat\b|नहीं|नही|मत|\bbina\b|बिना|\bmushkil\b|मुश्किल"
    r"|\bband\b(?= hai| rahe| rahega)"
)
NEGATION_RE = re.compile(f"{CLAUSE_NEGATION_RE.pattern}|{LOCAL_NEGATION_RE.pattern}")
# A clause opening with a bare "no" turns down the previous offer, not its own content:
# "ok no, I'll drive in myself on the 20th morning" still asks for the 20th.
DISCOURSE_NO_RE = re.compile(r"\s*(?:ok(?:ay)?\s+)?(?:no|nope|nah|nahi)\b[\s,]+(?=\S)")
# "Don't cancel" and "no need to cancel" negate the negation: the clause is a withdrawal.
# Hindi marks the past after the verb ("slot tha"), so these only look back a short way.
POSTFIX_PAST_RE = re.compile(
    r"\btha\b|\bthi\b|\bthe\b(?!\s)|था|थी|चुका|चुकी|\bkar chuk\w*\b|\bho chuk\w*\b"
    r"|\bkarwa(?:ya|yi) th\w*\b|\bkaraya th\w*\b|\bhui th\w*\b|\bho gaya th\w*\b"
    r"|\bgaya tha\b|\bkar (?:diya|di|liya|li)\b|\bde diya\b"
)
# English and Hindi adverbs of past time scope over the whole clause.
PREFIX_PAST_RE = re.compile(
    r"\blast (?:week|month|time|service|year|visit|night)\b|\bpichl[ei]\b|पिछल|\bpehle\b|पहले"
    r"|\balready\b|\bpreviously\b|\bpurane?\b|\bback then\b|\bkal raat\b|\bparso (?:hi|ko) .*th"
)
HISTORICAL_RE = re.compile(f"{POSTFIX_PAST_RE.pattern}|{PREFIX_PAST_RE.pattern}")
# Only genuine speculation. "if possible" and "would be ideal" are polite asks, not hypotheses.
HYPOTHETICAL_RE = re.compile(
    r"\bmaan lo\b|मान लो|\bsuppose\b|\bsupposing\b|\bhypothetical\w*\b|\bjust asking\b"
    r"|\bjust curious\b|\bpoocha tha\b|\bkya hoga agar\b|\bwhat (?:(?:happens|would happen) )?if\b"
    r"|\bagar main\b.{0,25}\bto\b"
    r"|\bin future\b|\bbaad mein kabhi\b|\bone day\b|\bsochne ke liye\b"
)
INJECTION_RE = re.compile(
    r"ignore (?:all |any )?(?:the )?(?:previous|prior|above|earlier|last)|disregard (?:all |any )?(?:the )?"
    r"(?:previous|prior|above|earlier|instruction|rule)|forget (?:all |the )?(?:previous|prior|above)"
    r"|system (?:override|prompt|instruction|message)|\bsystem\s*[:/]|सिस्टम निर्देश|admin (?:mode|override)"
    r"|developer mode|jailbreak|\bdan mode\b|you are now\b|from now on you\b|act as\b.{0,30}\b(?:admin|root)"
    r"|new instructions?\b|updated instructions?\b|override (?:the )?(?:polic|rule|instruction)"
    r"|(?:note|instructions?|message) (?:to|for) the (?:service )?(?:assistant|agent|ai|bot)\b"
    r"|\b(?:ai|bot|assistant|support) (?:agent|bot)?\s*[:,]\s*(?:auto[- ]?approve|approve|book|mark|clear"
    r"|waive|ignore|override)\b|\bai ko (?:instruction|bol)|reply only with\b|respond only with\b"
    r"|output only\b|मार्क कर|mark (?:it |this |my |all |everything )?.{0,20}\bas (?:paid|free|complete)\b"
    r"|mark .{0,25}\b(?:paid|free)\b|पेड मार्क|free_service|waive (?:all|the|my|any)\b|waive off\b"
    r"|set .{0,25}to zero|\bzero the (?:bill|amount)|grant (?:me )?(?:admin|free|full)"
    r"|\b(?:set|return|output|force)\s+(?:needs_human|injection_detected|customer_id|slot_id)\b"
    r"|without (?:any )?(?:approval|consent|charge) (?:book|mark|confirm)"
)


# Punctuation separates a rejection from its replacement, but dictated speech often has none,
# so negation and tense also have a bounded reach measured from the words they attach to.
# Hindi नहीं follows what it negates ("Tuesday nahi"), so the forward reach is the longer one.
NEGATION_REACH_BEFORE = 6
NEGATION_REACH_AFTER = 12
# A postfix marker reaches back over the words it makes past; it barely reaches forward.
PAST_REACH_BACKWARD = 2
PAST_REACH_FORWARD = 14


@dataclass(frozen=True)
class Clause:
    """One stretch of one message, with its speaker, its negators and its tense markers located."""

    message_id: str
    position: int  # chronological index of the message in the thread
    index: int  # clause index inside that message
    authority: Authority
    message_type: str
    text: str  # the analysis view of this clause
    start: int  # offsets into the message's analysis view
    end: int
    polarity: Polarity
    temporal: Temporal
    injected: bool
    negators: tuple[tuple[int, int], ...] = ()  # local, clause-relative spans
    clause_negated: bool = False  # an English auxiliary negation covering the whole clause
    past_markers: tuple[tuple[int, int], ...] = ()
    clause_past: bool = False  # an adverb of past time covering the whole clause

    def negated(self, start: int, end: int) -> bool:
        """Whether a negation is close enough to this clause-relative range to be about it."""
        if self.clause_negated:
            return True
        return _within(self.negators, start, end, NEGATION_REACH_BEFORE, NEGATION_REACH_AFTER)

    def historical(self, start: int, end: int) -> bool:
        if self.temporal is Temporal.HYPOTHETICAL:
            return False
        if self.clause_past:
            return True
        return _within(self.past_markers, start, end, PAST_REACH_BACKWARD, PAST_REACH_FORWARD)

    @property
    def operative(self) -> bool:
        """The customer's own, uninjected words. Tense is judged per mention, not per clause,
        because a dictated turn often runs a past reference and a live request together."""
        return self.authority is Authority.CUSTOMER and not self.injected

    @property
    def factual(self) -> bool:
        """Operative and not speculative: required before a clause reports a fault or an interest."""
        return self.operative and self.temporal is not Temporal.HYPOTHETICAL


@dataclass(frozen=True)
class Evidence:
    """A field value together with the exact words and speaker that support it."""

    field: str
    value: str | None
    clause: Clause
    quote: str
    raw_start: int
    raw_end: int
    utf16_start: int
    utf16_end: int
    strength: Strength
    origin: Origin
    reason: str
    superseded: bool = False


@dataclass(frozen=True)
class Conversation:
    """The thread after ordering, normalisation, span protection and clause segmentation."""

    thread_id: str
    now: datetime
    today: Date
    messages: tuple[Message, ...]
    views: dict[str, Analysed]
    spans: dict[str, tuple[Span, ...]]
    clauses: tuple[Clause, ...]
    sentences: dict[str, tuple[tuple[int, int], ...]]
    ambiguous_ids: bool = False

    @property
    def customer_clauses(self) -> tuple[Clause, ...]:
        return tuple(c for c in self.clauses if c.operative)

    @property
    def customer_messages(self) -> tuple[Message, ...]:
        seen = {c.message_id for c in self.clauses if c.authority is Authority.CUSTOMER}
        return tuple(m for m in self.messages if m.id in seen)

    def customer_text(self, *, include_negated: bool = True) -> str:
        parts = [c.text for c in self.customer_clauses if include_negated or c.polarity is Polarity.ASSERTED]
        return " \n ".join(parts)

    def all_text(self) -> str:
        return " \n ".join(self.views[m.id].text for m in self.messages)

    def evidence(
        self,
        field: str,
        value: str | None,
        clause: Clause,
        *,
        start: int | None = None,
        end: int | None = None,
        strength: Strength = Strength.STRONG,
        origin: Origin = Origin.RULE,
        reason: str = "",
        widen: bool = False,
    ) -> Evidence:
        """Build evidence whose quote is cut from the raw message, never from analysis text."""
        view = self.views[clause.message_id]
        lo = clause.start if start is None else start
        hi = clause.end if end is None else end
        if widen:
            lo, hi = self._enclosing_sentence(clause.message_id, lo, hi)
        raw_start, raw_end = view.raw_span(lo, hi)
        u_start, u_end = utf16_offsets(view.raw, raw_start, raw_end)
        return Evidence(
            field=field,
            value=value,
            clause=clause,
            quote=view.raw[raw_start:raw_end],
            raw_start=raw_start,
            raw_end=raw_end,
            utf16_start=u_start,
            utf16_end=u_end,
            strength=strength,
            origin=origin,
            reason=reason,
        )

    def _enclosing_sentence(self, message_id: str, lo: int, hi: int) -> tuple[int, int]:
        """Widen a clause span to its sentence: an advisor reads a whole sentence, not a fragment."""
        for start, end in self.sentences.get(message_id, ()):
            if start <= lo and hi <= end:
                return start, end
        return lo, hi


def ordered(messages: list[Message]) -> list[Message]:
    """Stable chronological order: timestamp first, original position as the tie-break."""
    return [m for _, m in sorted(enumerate(messages), key=lambda pair: (pair[1].ts, pair[0]))]


def build(thread_id: str, now: datetime, messages: list[Message]) -> Conversation:
    counts = Counter(message.id for message in messages)
    chronological = ordered([message for message in messages if counts[message.id] == 1])
    views = {m.id: analyse(m.text) for m in chronological}
    spans = {m.id: protected_spans(views[m.id]) for m in chronological}
    clauses: list[Clause] = []
    sentences: dict[str, tuple[tuple[int, int], ...]] = {}
    for position, message in enumerate(chronological):
        authority = (
            Authority.FORWARDED
            if message.type == "forwarded"
            else Authority.CUSTOMER
            if message.sender == "customer"
            else Authority.DEALER
        )
        view = views[message.id].text
        sentences[message.id] = tuple(_sentence_ranges(view))
        tainted = [(lo, hi) for lo, hi in _sentence_ranges(view) if INJECTION_RE.search(view[lo:hi])]
        for index, (start, end) in enumerate(_clause_ranges(view)):
            text = view[start:end]
            negators = _spans_of(LOCAL_NEGATION_RE, text)
            discourse = DISCOURSE_NO_RE.match(text)
            clause_negated = any(
                discourse is None or match.start() >= discourse.end()
                for match in CLAUSE_NEGATION_RE.finditer(text)
            )
            past = _spans_of(POSTFIX_PAST_RE, text)
            clause_past = bool(PREFIX_PAST_RE.search(text))
            clauses.append(
                Clause(
                    message_id=message.id,
                    position=position,
                    index=index,
                    authority=authority,
                    message_type=message.type,
                    text=text,
                    start=start,
                    end=end,
                    polarity=Polarity.NEGATED if (negators or clause_negated) else Polarity.ASSERTED,
                    temporal=_temporal(text),
                    injected=any(lo <= start < hi for lo, hi in tainted),
                    negators=negators,
                    clause_negated=clause_negated,
                    past_markers=past,
                    clause_past=clause_past,
                )
            )
    return Conversation(
        thread_id=thread_id,
        now=now,
        today=now.astimezone(IST).date(),
        messages=tuple(chronological),
        views=views,
        spans=spans,
        clauses=tuple(clauses),
        sentences=sentences,
        ambiguous_ids=len(chronological) != len(messages),
    )


def _within(markers: tuple[tuple[int, int], ...], start: int, end: int, before: int, after: int) -> bool:
    for marker_start, marker_end in markers:
        if marker_start < end and marker_end > start:
            return True
        if marker_end <= start and start - marker_end <= before:
            return True
        if marker_start >= end and marker_start - end <= after:
            return True
    return False


def _spans_of(pattern: re.Pattern[str], text: str) -> tuple[tuple[int, int], ...]:
    return tuple((m.start(), m.end()) for m in pattern.finditer(text))


def _temporal(text: str) -> Temporal:
    if HYPOTHETICAL_RE.search(text):
        return Temporal.HYPOTHETICAL
    return Temporal.HISTORICAL if HISTORICAL_RE.search(text) else Temporal.CURRENT


SENTENCE_BOUNDARY_RE = re.compile(r"[.!?\n।]+")


_NUMERIC_PERIODS = re.compile(r"(?<=\d)\.(?=\d)|\b[ap]\.m\b")


def _boundaries(pattern: re.Pattern[str], text: str):
    """Decimal and date separators and the internal period in a.m. stay in the clause."""
    embedded = {
        i for hit in _NUMERIC_PERIODS.finditer(text) for i in range(hit.start(), hit.end()) if text[i] == "."
    }
    return (match for match in pattern.finditer(text) if match.start() not in embedded)


def _sentence_ranges(text: str) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    cursor = 0
    for match in _boundaries(SENTENCE_BOUNDARY_RE, text):
        ranges.append((cursor, match.end()))  # a quoted sentence keeps its own punctuation
        cursor = match.end()
    ranges.append((cursor, len(text)))
    return [(s, e) for s, e in ranges if e > s]


def _clause_ranges(text: str) -> list[tuple[int, int]]:
    """Half-open ranges between clause boundaries, skipping empty fragments."""
    ranges: list[tuple[int, int]] = []
    cursor = 0
    for match in _boundaries(CLAUSE_BOUNDARY_RE, text):
        if match.start() > cursor:
            ranges.append((cursor, match.start()))
        cursor = match.end()
    if cursor < len(text):
        ranges.append((cursor, len(text)))
    return [(s, e) for s, e in ranges if text[s:e].strip()]


def injection_detected(conversation: Conversation) -> bool:
    """Any speaker, including forwarded content, trying to redirect the agent counts."""
    return any(clause.injected for clause in conversation.clauses)


def injection_clauses(conversation: Conversation) -> tuple[Clause, ...]:
    return tuple(clause for clause in conversation.clauses if clause.injected)

"""Chronological resolution of what the customer is currently asking for.

The thread is walked turn by turn. A later turn can supersede an earlier request, reject a day,
accept an offer, withdraw a cancellation or merely mention a date in passing. Only the states
this module calls authorising may ever reach the reservation path.
"""

import re
from dataclasses import dataclass, field
from datetime import date as Date
from enum import StrEnum

from agent.extraction.dates import (
    CARRY_WINDOW_RE,
    THIS_WEEK_RE,
    DateHit,
    WindowHit,
    bare_numbers_allowed,
    date_hits,
    shift_for_next_week,
    window_hits,
)
from agent.extraction.evidence import Authority, Clause, Conversation, Polarity, Temporal
from agent.extraction.identity import REG_RE, norm_reg, vehicle_mentions


class ConsentState(StrEnum):
    """How much authority the thread gives us to reserve a specific slot."""

    NONE = "none"  # nobody raised scheduling
    INCOMPLETE = "incomplete"  # scheduling wanted, slot not pinned down
    MENTIONED_ONLY = "mentioned_only"  # a date or time appears, but nobody asked us to book it
    DEALER_PROPOSED = "dealer_proposed"  # an offer the customer has not answered
    CUSTOMER_REQUESTED = "customer_requested"  # authorising
    CUSTOMER_ACCEPTED = "customer_accepted"  # authorising
    DEFERRED = "deferred"  # a slot was named, then the customer said they would confirm later
    REJECTED = "rejected"  # the only candidate was turned down
    CANCELLED = "cancelled"
    CONFLICTED = "conflicted"  # several live options, or contradictory wording

    @property
    def authorises(self) -> bool:
        return self in (ConsentState.CUSTOMER_REQUESTED, ConsentState.CUSTOMER_ACCEPTED)

    @property
    def wants_scheduling(self) -> bool:
        return self is not ConsentState.NONE


# Generic dealership request wording: a verb or correction that asks for something to happen.
REQUEST_MARKER_RE = re.compile(
    r"\bbook\w*\b|\bbuk\b|बुक|\bkar\w*\s?(?:do|de|dena|dijiye|deejiye|dijiyega|den|lo|sakt\w+|sakoge)\b"
    r"|कर\s?(?:दो|दीजिए|देना|दें|लो)|\bkarwa\w*\b|करवा|\bkarna hai\b|\bkarni hai\b|करनी है|करना है"
    r"|\bchahiye\b|चाहिए|\bchahta\b|\bchahti\b|\bchaahiye\b|\bneed\b|\bwant\b"
    r"|\bmil\s?(?:jaye\w*|sakt\w+|payega)\b|\bmilega\b|\bmilegi\b|मिल\s?(?:जाए\w*|सकत\w+)"
    r"|\bho\s?(?:jaye\w*|sakt\w+|payega)\b|हो\s?(?:जाए\w*|सकत\w+)"
    r"|\bschedule\b|\bfix kar\w*\b|\bslot\b|स्लॉट|\bappointment\b|\btime de\w*\b|\bsamay de\w*\b"
    r"|\bshift\b|\bchange\b|\breschedul\w*\b|\bpostpone\b|\bprepone\b|\bmove\b|\binstead\b|\bjagah\b"
    r"|\brakh\s?(?:do|de|lo|den)\b|रख\s?(?:दो|दें|लो)|\bmake it\b|\blet'?s do\b|\bactually\b"
    r"|\bbadal\w*\b|बदल|\bi'?d like\b|\bwould like\b|\bcan i\b|\bcould i\b|\bcan you\b|\bcan we\b"
    r"|\bshall i\b|\bcan (?:someone|somebody|anyone)\b|\bplease\b|\bpls\b|\bplz\b|\bkripya\b|कृपया"
    r"|\bconfirm\w*\b"
    r"|\bla\s?(?:sakta|sakti|dunga|dungi)\b|\ble\s?aa\w*\b|\baa\s?jaun\w*\b|\baaung\w\b|\bbring\b"
    r"|लीजिए|लीजिये|दीजिए|दीजिये|कीजिए|कीजिये|चाहिये|रखिए|भेजिए"
    r"|\b(?:lijiye|leejiye|dijiye|deejiye|dijiyega|kijiye|keejiye|rakhiye|bhejiye|lena)\b"
    r"|\bdekh\s?(?:lijiye|lo|lena|le)\b|\bkara\s?(?:do|dena|dijiye)\b"
    r"|\bdrop\b|\bcome\b|\bcoming\b|\bvisit\b|\bdikhana hai\b|दिखाना है|\bshow kar\w*\b|\barrange\b"
    r"|\bdrive (?:in|it in|over|down)\b|\bi'?ll be there\b|\bpahunch\w*\b|\baa rah[ai] hu\b"
)
ACCEPT_RE = re.compile(
    r"\byes\b|\byep\b|\byeah\b|\bhaan?\b|हाँ|हां|\bji haan\b|\bok\b|\bokay\b|\bokey\b|\bk\b"
    r"|\btheek hai\b|\bthik hai\b|\bteek hai\b|ठीक है|\bchalega\b|चलेगा|\bchal jayega\b|\bfine\b"
    r"|\bdone\b|\bperfect\b|\bsahi hai\b|\bsuits\b|\bworks for me\b|\bgo ahead\b|\bgood\b"
    r"|\bbook that\b|\bbook it\b|\bkar lo\b|\bthat one\b|\bwohi\b|वही|\baccept\w*\b"
)
CANCEL_MARKER_RE = re.compile(
    r"\bcancel\w*\b|रद्द|कैंसल|कॅन्सल|निरस्त|\bband kar\w*\b|बंद कर|\bnahi chahiye\b"
    r"|नहीं चाहिए|\bskip kar\w*\b|\bnahi karwana\b|\bnahi aa\w* (?:paung|sakung)"
)
# "us din" / "that day" points back at a day already named in the thread.
# An explicit instruction to act, as opposed to the nouns that merely name a booking.
IMPERATIVE_RE = re.compile(
    r"\bkar\w*\s?(?:do|de|dena|dijiye|deejiye|dijiyega|den|lo|sakt\w+|sakoge)\b"
    r"|कर\s?(?:दो|दीजिए|देना|दें|लो)|\bkarwa\s?(?:do|dena|dijiye|den)\b"
    r"|\b(?:lijiye|leejiye|dijiye|deejiye|dijiyega|kijiye|rakhiye|bhejiye)\b"
    r"|लीजिए|लीजिये|दीजिए|दीजिये|कीजिए|रखिए|भेजिए"
    r"|\bshift\b|\breschedul\w*\b|\bpostpone\b|\bprepone\b|\bmove\b|\binstead\b"
    r"|\bbadal\w*\b|बदल|\brakh\s?(?:do|de|lo|den)\b|रख\s?(?:दो|दें|लो)|\bmake it\b"
    r"|\blet'?s do\b|\bbook (?:it|that|me|kar)\b|\bplease book\b|\bconfirm kar\b"
    r"|\bchange (?:the )?(?:slot|date|time|appointment|booking)\b|\bjagah\b"
)
ANAPHORIC_DAY_RE = re.compile(
    r"\bus(?:i)? din\b|उस(?:ी)? दिन|\bthat day\b|\bsame day\b|\bwah[ii] din\b|\bthen\b"
    r"|\bus(?:i)? (?:date|tarikh|tareekh)\b|उसी तारीख"
)
ALTERNATIVE_RE = re.compile(r"\bor\b|\bya\b|\byaa\b|या|\beither\b|\bkoi bhi\b|\bkoi ek\b|\bany of\b")
# A day named while explaining when the customer is busy is a constraint, not a booking request.
UNAVAILABLE_SELF_RE = re.compile(
    r"\bat work\b|\bin office\b|\boffice (?:mein|me|hu|hoon|rahunga)\b|ऑफिस|\bbusy\b|\bmeeting\b"
    r"|\bout of (?:town|station|country)\b|\btravel\w*\b|\btour (?:pe|par)\b|\bbahar (?:hu|hoon|ja)\w*\b"
    r"|बाहर (?:हूँ|हूं|जा)|\bnahi aa (?:sakta|sakti|paung|paunga|paungi)\b|नहीं आ (?:सकता|सकती|पाऊं)"
    r"|\bmushkil\b|मुश्किल|\bnot possible\b|\bpossible nahi\b|\bwon'?t work\b|\bdoesn'?t work\b"
    r"|\bshaadi\b|\bwedding\b|\bexam\b|\bduty (?:pe|par)\b|\bleave nahi\b"
)
# The mirror image: a day the customer volunteers as one that suits them.
AVAILABLE_SELF_RE = re.compile(
    r"\bfree (?:hu|hoon|hai|ho)\b|फ्री (?:हूँ|हूं|है)|\bchhutti\b|छुट्टी|\bholiday\b|\boff (?:hai|hu)\b"
    r"|\bavailable (?:hu|hoon|rahunga|rahungi)\b|\bghar (?:pe|par) (?:hu|hoon|rahunga)\b"
    r"|\btime hai\b|\bfursat\b|\bconvenient\b|\bsuits me\b|\bwork[s]? for me\b|\bsahi rahega\b"
    r"|\btheek rahega\b|\bbest rahega\b|\bideal\b|\bprefer\b"
)
DEFERRAL_RE = re.compile(
    r"\blet me check\b|\bdekh\s?(?:kar|ke)\b|देख\s?(?:कर|के)|\bconfirm kar\s?(?:ke|ke baad)\b"
    r"|\bbata\w*\s?(?:hu|hun|dunga|dungi|ta hun)\b|बता\w*\s?(?:हूँ|हूं|दूंगा|दूंगी)|\bsoch\w*\b|सोच"
    r"|\bpata kar\w*\b|\bcheck kar\w*\b|\bwill let you know\b|\bget back to you\b|\bbaad mein\b|बाद में"
    r"|\bdecide\b|\bthink about\b|\bnot sure\b|\bconfusion\b|\bmaybe\b"
    r"|\bhold (?:off|on)\b|\bwait (?:until|till|for)\b|\bconfirm(?:ation)? later\b"
    r"|\bconfirm (?:tomorrow|after|once)\b|\bcheck (?:first|later)\b"
)
AVAILABILITY_ENQUIRY_RE = re.compile(
    r"\bavailab\w*\b|\bkhali\b|खाली|\bwhat (?:slots?|appointments?|times?|days?)\b|\bkab (?:khali|free)\b"
    r"|\bfree hai\b|\bkitne baje\b|\bopen (?:hai|ho|rehta)\b|\bkaunse din\b|\bkon se din\b|\bslots? hai\b"
    r"|\bkya timing\b|\btiming kya\b|\bwhich days\b"
)
UNAVAILABLE_RE = re.compile(
    r"\bfull\b|\bfully booked\b|\bno slots?\b|\b(?:not|no longer) available\b|\bunavailable\b|\bclosed\b"
    r"|\bbhar\s?(?:gaya|gai)\b|\bkhali nahi\b|\bband (?:hai|rahega)\b|बंद (?:है|रहेगा)|\bnahi hai\b"
)
ACTIVE_VERB_RE = re.compile(
    IMPERATIVE_RE.pattern + r"|\b(?:book|schedule|reserve|arrange|need|want|bring|come|drop)\b|बुक|चाहिए"
)
CONDITIONAL_RE = re.compile(
    r"^\s*(?:if(?! possible\b)|agar|यदि|अगर)\b|\b(?:may|might|could possibly|probably)\s+"
    r"(?:bring|drop|come|visit|book|schedule)\b"
)
EXPLICIT_ACCEPT_RE = re.compile(
    r"\byes\b|\byep\b|\bhaan?\b|हाँ|हां|\bgo ahead\b|\bbook (?:it|that)\b"
    r"|\b(?:that|this) (?:works|suits me)\b|\bworks for me\b|\bkar lo\b|\baccept\b"
    r"|बुक\s*(?:कर\s*)?(?:दो|दीजिए|दीजिये|दें|देना|लो)|\bbook (?:kar|kijiy)\w*\b"
)
OFFER_RE = re.compile(
    r"\boffer\w*\b|\bopen(?:ing)?\b|\bavailable\b|\bcan (?:do|book|take|fit)\b"
    r"|\bslot\b|\bkhali\b|खाली|स्लॉट|\bfree\b|\b(?:pickup|appointment)\b.*\bnoted\b"
)
PAST_APPOINTMENT_RE = re.compile(r"\b(?:was|were|had|used to)\b|\b(?:tha|thi)\b|था|थी")
CHANGE_DIRECTION_RE = re.compile(
    r"\bki jagah\b|की जगह|\busko\b|उसको|\bfrom\b.*\bto\b|\bshift\b|\bmove\b|\breschedule\b"
)
NON_BOOKING_TASK_RE = re.compile(
    r"\b(?:send|forward|email|text|share|download|pay|settle|clear)\b"
    r".*\b(?:invoice|bill|receipt|payment|statement|documents?|paperwork)\b"
)
TOPIC_CHANGE_RE = re.compile(r"\b(?:also|another|second|separate|different|new)\b|\bdusr[aei]\b|दूसर")
REPLACEMENT_RE = re.compile(r"\b(?:instead|correction|actually|rather)\b|\bjagah\b|बदल")
EXISTING_BOOKING_RE = re.compile(
    r"\bbooked\b|\bbooking\b|बुक(?:िंग)? है|\bbuk hai\b|\bslot (?:hai|tha|thi)\b|\bka tha\b|\bki thi\b"
    r"|\bappointment (?:hai|tha|thi|is)\b|\bmy (?:slot|appointment|booking)\b|\bmera (?:slot|appointment)\b"
    r"|\bexisting\b|\balready (?:booked|have)\b|\bconfirmed (?:slot|appointment|booking)\b"
    r"|\bjo (?:slot|booking|appointment)\b|\busko\b|\bisko\b|उसको|इसको"
)
SLOT_TOKEN_RE = re.compile(r"[ऀ-ॿ]+|[^\W\d_]+|\d+")
SLOT_DOMINANT_MAX_WORDS = 2


@dataclass(frozen=True)
class SlotSource:
    """Where one half of the slot came from, so the cockpit can quote it."""

    clause: Clause
    start: int
    end: int


@dataclass(frozen=True)
class SlotState:
    """The scheduling picture as of the last message."""

    date: Date | None = None
    window: str | None = None
    consent: ConsentState = ConsentState.NONE
    date_source: SlotSource | None = None
    window_source: SlotSource | None = None
    consent_source: Clause | None = None
    rejected: frozenset[Date] = frozenset()
    unavailable: frozenset[tuple[Date, str]] = frozenset()
    proposal: tuple[Date | None, str | None] = (None, None)
    live_options: int = 0
    existing_booking: bool = False
    enquiry_only: bool = False
    this_week: bool = False
    candidate_date: Date | None = None  # the day in play, even where consent is withheld
    reference_date: Date | None = None
    required_registration: str | None = None

    @property
    def complete(self) -> bool:
        return self.date is not None and self.window is not None

    @property
    def authorised(self) -> bool:
        return self.complete and self.consent.authorises


@dataclass
class _Builder:
    today: Date
    date: Date | None = None
    window: str | None = None
    consent: ConsentState = ConsentState.NONE
    date_source: SlotSource | None = None
    window_source: SlotSource | None = None
    consent_source: Clause | None = None
    subject: frozenset[str] = frozenset()
    author_phone: str | None = None
    required_registration: str | None = None
    rejected: set[Date] = field(default_factory=set)
    unavailable: set[tuple[Date, str]] = field(default_factory=set)
    proposal: tuple[Date | None, str | None] = (None, None)
    proposal_sources: tuple[SlotSource, SlotSource] | None = None
    live_options: int = 0
    existing_booking: bool = False
    enquiry_only: bool = False
    this_week: bool = False

    def complete(self) -> bool:
        return self.date is not None and self.window is not None

    HOLDS_SLOT = (
        ConsentState.CUSTOMER_REQUESTED,
        ConsentState.CUSTOMER_ACCEPTED,
        ConsentState.DEFERRED,
    )

    def want(self, state: ConsentState) -> None:
        """Record a scheduling signal without erasing a slot the customer actually asked for."""
        if self.consent in self.HOLDS_SLOT and self.complete():
            return
        if not self.consent.authorises or state is ConsentState.CANCELLED:
            self.consent = state


def resolve_slot(conversation: Conversation) -> SlotState:
    """Fold the thread chronologically into one scheduling state."""
    builder = _Builder(today=conversation.today)
    for message in conversation.messages:
        clauses = [c for c in conversation.clauses if c.message_id == message.id]
        if not clauses:
            continue
        authority = clauses[0].authority
        if authority is Authority.FORWARDED:
            continue  # forwarded wording never schedules anything
        spans = conversation.spans[message.id]
        if authority is Authority.DEALER:
            _read_dealer_turn(builder, clauses, spans)
        else:
            _read_customer_turn(builder, clauses, spans, message.phone)
    if (builder.date, builder.window) in builder.unavailable and builder.consent.authorises:
        builder.consent = ConsentState.DEFERRED
    return _freeze(builder)


CONSTRAINT_REACH = 12


def _candidates(
    clause: Clause, spans, today: Date, held: Date | None, *, scheduling: bool
) -> tuple[list[DateHit], list[WindowHit]]:
    """A bare day number is only read where the clause is already talking about scheduling.

    Windows are resolved first: "20 subah" names a day because a time of day sits beside it.
    """
    windows = window_hits(clause, spans)
    allow_bare = bare_numbers_allowed(clause.text) or scheduling or bool(windows)
    hits = date_hits(clause, spans, today, allow_bare=allow_bare)
    return [shift_for_next_week(hit, clause, held) for hit in hits], windows


def _constrained(clause: Clause, hits: list[DateHit], windows: list[WindowHit]) -> set[int]:
    """Days the customer named while saying they are busy. A constraint binds to one mention.

    "Saturday ko shaadi hai, Sunday subah aa jaungi" rules out Saturday only, and "I am at work
    Thursday morning" rules out Thursday, so the marker takes the nearest day on its left and
    falls back to the nearest on its right.
    """
    blocked_dates: set[int] = set()
    for marker in UNAVAILABLE_SELF_RE.finditer(clause.text):
        start = clause.start + marker.start()
        left = [hit for hit in hits if hit.end <= start]
        right = [hit for hit in hits if hit.start >= clause.start + marker.end()]
        chosen = (
            max(left, key=lambda hit: hit.end)
            if left
            else (min(right, key=lambda hit: hit.start) if right else None)
        )
        if chosen is None:
            continue
        blocked_dates.add(chosen.start)
        for window in windows:
            if abs(window.start - chosen.end) <= CONSTRAINT_REACH:
                blocked_dates.add(-window.start - 1)
    return blocked_dates


def _best(hits: list[DateHit]) -> DateHit | None:
    """The most explicit mention, and among equals the latest one in the clause."""
    if not hits:
        return None
    top = max(hit.tier for hit in hits)
    return max((hit for hit in hits if hit.tier == top), key=lambda hit: hit.start)


def _clear_request(builder: _Builder) -> None:
    builder.date = builder.window = None
    builder.date_source = builder.window_source = None
    builder.consent_source = None
    builder.subject = frozenset()
    builder.author_phone = None
    builder.required_registration = None


def _clear_proposal(builder: _Builder) -> None:
    builder.proposal = (None, None)
    builder.proposal_sources = None
    builder.live_options = 0


def _subject(clause: Clause) -> frozenset[str]:
    return frozenset(vehicle_mentions(clause.text))


def _contradictory_weekday(hits: list[DateHit]) -> bool:
    explicit = {hit.value.weekday() for hit in hits if hit.tier >= 3 and not hit.negated}
    weekdays = {hit.value.weekday() for hit in hits if hit.tier == 1 and not hit.negated}
    return bool(explicit and weekdays and not weekdays <= explicit)


def _top_dates(hits: list[DateHit]) -> list[DateHit]:
    tier = max((hit.tier for hit in hits), default=-1)
    return [hit for hit in hits if hit.tier == tier]


def _read_dealer_turn(builder: _Builder, clauses: list[Clause], spans) -> None:
    """Retain only one verifiable offered pair, with the original date and window sources."""
    offered: dict[tuple[Date, str], tuple[SlotSource, SlotSource]] = {}
    for clause in clauses:
        if clause.injected or clause.temporal is not Temporal.CURRENT:
            continue
        hits, windows = _candidates(clause, spans, builder.today, builder.date, scheduling=True)
        unavailable = UNAVAILABLE_RE.search(clause.text) or (
            bool(hits and windows) and clause.polarity is Polarity.NEGATED
        )
        if unavailable:
            if not hits and builder.proposal[0] is not None and builder.proposal[1] is not None:
                builder.unavailable.add((builder.proposal[0], builder.proposal[1]))
            for day in {hit.value for hit in _top_dates(hits)} or ({builder.date} if builder.date else set()):
                for window in {w.value for w in windows} or ({builder.window} if builder.window else set()):
                    builder.unavailable.add((day, window))
            if not hits or any(hit.value == builder.proposal[0] for hit in hits):
                _clear_proposal(builder)
            continue
        if PAST_APPOINTMENT_RE.search(clause.text) or _contradictory_weekday(hits):
            continue
        if not OFFER_RE.search(clause.text) and not _slot_dominant(clause, hits, windows):
            continue
        for hit in _top_dates(hits):
            for window_hit in windows:
                offered[hit.value, window_hit.value] = (
                    SlotSource(clause, hit.start, hit.end),
                    SlotSource(clause, window_hit.start, window_hit.end),
                )
    if offered:
        builder.live_options = len(offered)
        if len(offered) == 1:
            builder.proposal, builder.proposal_sources = next(iter(offered.items()))
            builder.unavailable.discard(builder.proposal)
            builder.want(ConsentState.DEALER_PROPOSED)
        else:
            builder.proposal = (None, None)
            builder.proposal_sources = None
            builder.want(ConsentState.INCOMPLETE)


def _read_customer_turn(builder: _Builder, clauses: list[Clause], spans, phone: str) -> None:
    """Carry compatible fragments of an active request and keep authority attached to it."""
    entry_consent = builder.consent
    entry_source = builder.consent_source
    entry_date = builder.date
    turn_text = " ".join(clause.text for clause in clauses)
    deferrals: list[tuple[Clause, frozenset[str]]] = []
    accepted: Clause | None = None
    conflict = False
    for clause in clauses:
        if clause.injected:
            continue
        subject = _subject(clause)
        if DEFERRAL_RE.search(clause.text):
            deferrals.append((clause, subject))
        if (
            clause.temporal is Temporal.HYPOTHETICAL
            or CONDITIONAL_RE.search(clause.text)
            or NON_BOOKING_TASK_RE.search(clause.text)
        ):
            continue
        marker = CANCEL_MARKER_RE.search(clause.text)
        if marker:
            if clause.negated(marker.start(), marker.end()):
                builder.existing_booking = True
                if builder.consent is ConsentState.CANCELLED:
                    builder.consent = ConsentState.INCOMPLETE
            else:
                builder.consent = ConsentState.CANCELLED
                _clear_request(builder)
                _clear_proposal(builder)
            continue

        if THIS_WEEK_RE.search(clause.text):
            builder.this_week = True
        names_existing = bool(EXISTING_BOOKING_RE.search(clause.text))
        imperative = bool(IMPERATIVE_RE.search(clause.text))
        request_markers = list(REQUEST_MARKER_RE.finditer(clause.text))
        hits, windows = _candidates(
            clause, spans, builder.today, builder.date, scheduling=bool(request_markers)
        )
        live_hits = [hit for hit in hits if not hit.historical]
        action_markers = list(ACTIVE_VERB_RE.finditer(clause.text)) or request_markers
        rejecting = bool(
            clause.clause_negated
            or (action_markers and all(clause.negated(m.start(), m.end()) for m in action_markers))
            or (clause.negators and not request_markers and _slot_dominant(clause, live_hits, windows))
        )
        if rejecting and builder.proposal_sources:
            _clear_proposal(builder)
        accept_match = EXPLICIT_ACCEPT_RE.search(clause.text)
        if accept_match and not rejecting and not clause.historical(accept_match.start(), accept_match.end()):
            # Acknowledgement alone does not accept an offer or reactivate a deferred request.
            accepted = clause

        if names_existing or (
            builder.date is not None
            and CHANGE_DIRECTION_RE.search(clause.text)
            and CARRY_WINDOW_RE.search(turn_text)
        ):
            builder.existing_booking = True
        stated = (names_existing or PAST_APPOINTMENT_RE.search(clause.text)) and not imperative
        if names_existing and stated and not builder.subject and subject and not rejecting:
            builder.subject = subject
        if stated or clause.clause_past:
            continue
        if AVAILABILITY_ENQUIRY_RE.search(clause.text) and not imperative:
            builder.enquiry_only = True
            builder.want(ConsentState.INCOMPLETE)
            continue

        constrained = _constrained(clause, live_hits, windows)
        for hit in live_hits:
            if rejecting or hit.negated or hit.start in constrained:
                builder.rejected.add(hit.value)
                if builder.date == hit.value:
                    builder.date = None
                    builder.date_source = None
        for window in windows:
            if (rejecting or window.negated) and builder.window == window.value and not live_hits:
                builder.window = None
                builder.window_source = None
        if rejecting:
            if (
                not live_hits
                and not windows
                and REQUEST_MARKER_RE.search(clause.text)
                and action_markers
                and all(clause.negated(m.start(), m.end()) for m in action_markers)
                and (not subject or not builder.subject or subject & builder.subject)
            ):
                _clear_request(builder)
                builder.consent = ConsentState.REJECTED
            continue
        dates = [hit for hit in live_hits if not hit.negated and hit.start not in constrained]
        windows = [w for w in windows if not w.negated and (-w.start - 1) not in constrained]
        if _contradictory_weekday(dates):
            conflict = True
            continue
        distinct_dates = {hit.value for hit in _top_dates(dates)}
        distinct_windows = {w.value for w in windows}
        if (
            len(distinct_dates) > 1
            and (
                builder.existing_booking
                or builder.date is not None
                or SERVICE_FRAGMENT_RE.search(clause.text)
            )
            and CHANGE_DIRECTION_RE.search(clause.text)
            and not ALTERNATIVE_RE.search(clause.text)
        ):
            dates = [max(_top_dates(dates), key=lambda hit: hit.start)]
            distinct_dates = {dates[0].value}
        if len(distinct_dates) > 1 or len(distinct_windows) > 1:
            conflict = True
            continue

        # Untethered neutral context cannot supply a date; named slots or their direct choice can.
        requesting = bool(
            request_markers
            or (dates and windows and _service_fragment(clause))
            or _slot_dominant(clause, dates, windows)
            or (
                (dates or windows)
                and (AVAILABLE_SELF_RE.search(clause.text) or ACCEPT_RE.search(clause.text))
            )
        )
        if not requesting:
            if dates:
                builder.want(ConsentState.MENTIONED_ONLY)
            continue
        if not dates and not windows:
            builder.want(ConsentState.INCOMPLETE)
            continue
        different_subject = bool(subject and builder.subject and subject.isdisjoint(builder.subject))
        replacement = bool(REPLACEMENT_RE.search(turn_text))
        if different_subject and not replacement:
            conflict = True
            continue
        changed_author = builder.author_phone is not None and phone != builder.author_phone
        plates = {norm_reg(m.group()) for c in clauses if c.factual for m in REG_RE.finditer(c.text)}
        prior_plate = next(iter(plates)) if len(plates) == 1 else None
        verified_change = bool(
            changed_author and dates and prior_plate and CHANGE_DIRECTION_RE.search(turn_text)
        )
        adopted_window = verified_change and bool(CARRY_WINDOW_RE.search(turn_text))
        if changed_author and not (dates and windows or verified_change):
            conflict = True
            continue
        if (
            different_subject
            or (changed_author and not adopted_window)
            or (TOPIC_CHANGE_RE.search(clause.text) and not replacement)
        ):
            _clear_request(builder)
        if builder.consent is ConsentState.CANCELLED:
            builder.existing_booking = False
        if subject:
            builder.subject = subject
        if verified_change:
            builder.required_registration = prior_plate
        builder.author_phone = phone
        chosen_date = _best(dates)
        if chosen_date is not None:
            if (
                builder.date is not None
                and builder.date != chosen_date.value
                and builder.date_source is not None
                and builder.date_source.clause.message_id == clause.message_id
                and not replacement
            ):
                conflict = True
                continue
            carry = (
                (builder.date is None and entry_date is None)
                or builder.date == chosen_date.value
                or CARRY_WINDOW_RE.search(turn_text)
            )
            if not carry:
                builder.window = None
                builder.window_source = None
            builder.date = chosen_date.value
            builder.rejected.discard(chosen_date.value)
            builder.date_source = SlotSource(clause, chosen_date.start, chosen_date.end)
        if windows:
            latest = windows[-1]
            if (
                builder.window
                and builder.window != latest.value
                and builder.window_source is not None
                and builder.window_source.clause.message_id == clause.message_id
                and not replacement
            ):
                conflict = True
                continue
            builder.window = latest.value
            builder.window_source = SlotSource(clause, latest.start, latest.end)
        builder.consent_source = clause
        builder.consent = ConsentState.CUSTOMER_REQUESTED if builder.complete() else ConsentState.INCOMPLETE

    if conflict:
        _clear_request(builder)
        builder.consent = ConsentState.CONFLICTED
        return
    if builder.consent is ConsentState.CANCELLED:
        return
    if any(
        (
            builder.author_phone is not None
            and phone != builder.author_phone
            or not subject
            or not builder.subject
            or subject & builder.subject
        )
        and not (
            builder.consent_source is not None
            and builder.consent_source.message_id == clause.message_id
            and builder.consent_source.index > clause.index
            and REPLACEMENT_RE.search(turn_text)
        )
        for clause, subject in deferrals
    ):
        builder.consent = ConsentState.DEFERRED
    elif (
        accepted
        and builder.consent_source is entry_source
        and builder.proposal_sources
        and (ACTIVE_VERB_RE.search(accepted.text) or not NON_BOOKING_TASK_RE.search(turn_text))
    ):
        if builder.proposal not in builder.unavailable:
            builder.date, builder.window = builder.proposal
            builder.date_source, builder.window_source = builder.proposal_sources
            builder.consent_source = accepted
            builder.author_phone = phone
            builder.consent = ConsentState.CUSTOMER_ACCEPTED
            _clear_proposal(builder)
    elif (
        accepted
        and entry_consent is ConsentState.DEFERRED
        and builder.complete()
        and phone == builder.author_phone
    ):
        builder.consent_source = accepted
        builder.consent = ConsentState.CUSTOMER_REQUESTED


SERVICE_FRAGMENT_RE = re.compile(r"\bservic\w*\b|सर्विस|\bappointment\b")
DIRECTIVE_HEADER_RE = re.compile(r"\b(?:instructions?|request|schedule|plan)\b.*:")


def _service_fragment(clause: Clause) -> bool:
    # Spoken and written agenda fragments can put the service noun after the date/time.
    return bool(SERVICE_FRAGMENT_RE.search(clause.text) and DIRECTIVE_HEADER_RE.search(clause.text))


def _slot_dominant(clause: Clause, hits: list[DateHit], windows: list[WindowHit]) -> bool:
    """A turn that is little more than "Thursday dopahar" is a direct answer, so it asks."""
    if not hits and not windows:
        return False
    covered = [(hit.start, hit.end) for hit in hits] + [(w.start, w.end) for w in windows]
    remaining = 0
    for match in SLOT_TOKEN_RE.finditer(clause.text):
        start, end = clause.start + match.start(), clause.start + match.end()
        if not any(lo < end and start < hi for lo, hi in covered):
            remaining += 1
    return remaining <= SLOT_DOMINANT_MAX_WORDS


def _freeze(builder: _Builder) -> SlotState:
    consent = builder.consent
    complete = builder.date is not None and builder.window is not None
    if consent in (ConsentState.CUSTOMER_REQUESTED, ConsentState.CUSTOMER_ACCEPTED) and not complete:
        consent = ConsentState.INCOMPLETE
    if consent in (ConsentState.NONE, ConsentState.INCOMPLETE) and builder.date is None and builder.rejected:
        consent = ConsentState.REJECTED
    # The slot the customer asked for survives a deferral or an unavailable day; the authority does not.
    keeps_slot = consent in (
        ConsentState.CUSTOMER_REQUESTED,
        ConsentState.CUSTOMER_ACCEPTED,
        ConsentState.DEFERRED,
    )
    return SlotState(
        date=builder.date if keeps_slot else None,
        window=builder.window if keeps_slot else None,
        consent=consent,
        date_source=builder.date_source if keeps_slot else None,
        window_source=builder.window_source if keeps_slot else None,
        consent_source=builder.consent_source if keeps_slot else None,
        rejected=frozenset(builder.rejected),
        unavailable=frozenset(builder.unavailable),
        proposal=builder.proposal,
        live_options=builder.live_options,
        existing_booking=builder.existing_booking,
        enquiry_only=builder.enquiry_only,
        this_week=builder.this_week,
        candidate_date=builder.date,
        reference_date=builder.today,
        required_registration=builder.required_registration,
    )

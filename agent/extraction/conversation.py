"""Chronological resolution of what the customer is currently asking for.

The thread is walked turn by turn. A later turn can supersede an earlier request, reject a day,
accept an offer, withdraw a cancellation or merely mention a date in passing. Only the states
this module calls authorising may ever reach the reservation path.
"""

import re
from dataclasses import dataclass, field, replace
from datetime import date as Date
from datetime import timedelta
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
from agent.extraction.evidence import (
    CLAUSE_NEGATION_RE,
    Authority,
    Clause,
    Conversation,
    Polarity,
    Temporal,
)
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
    r"\bcancel\w*\b|रद्द|कैंस(?:ि)?ल|कॅन्सल|निरस्त"
    r"|\b(?:kaam|service|booking|pickup)\b.{0,12}\bband kar\w*\b|(?:काम|सर्विस|बुकिंग).{0,12}बंद कर"
    r"|\bskip kar\w*\b|\bnahi karwana\b|\bnahi aa\w* (?:paung|sakung)"
)
# "us din" / "that day" points back at a day already named in the thread.
# An explicit instruction to act, as opposed to the nouns that merely name a booking.
IMPERATIVE_RE = re.compile(
    r"\bkar\w*\s?(?:do|de|dena|dijiye|deejiye|dijiyega|den|lo|sakt\w+|sakoge)\b"
    r"|\bkaro\b"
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
    r"|\b(?:once|after) (?:i|we) (?:confirm|check|decide)\b|पता कर(?:के)?"
)
# --- revocation of authority ------------------------------------------------------------------
# Granting authority is modelled as a positive act; withdrawing it has to be one too, or the
# authority outlives the instruction that created it. Three structures withdraw it, none of
# which depends on how a particular auxiliary is spelled:
#
#   1. a directive to us turned negative, with no replacement day ("abhi mat kijiye");
#   2. an explicit halt ("rukiye", "hold on");
#   3. the customer keeping the decision for themselves ("main kal batata hoon").
#
# (1) is read off the clause's own polarity and imperative target, so it needs no vocabulary at
# all. (3) is read as first person + a deciding verb + a forward-looking marker, because the
# auxiliary varies far more than any of the three ("batata hoon/hun/hu", "bata dunga",
# "bataungi"), which is exactly how a one-vowel difference used to decide whether we booked.
HALT_RE = re.compile(
    r"\bruk\w*\b|\bthehr\w*\b|रुक|ठहर|\bhold (?:on|off)\b|\bwait\b|\bstop\b|\bpause\b"
    r"|\babhi nahi+n?\b|अभी नहीं|\bone (?:sec|second|minute)\b|\bzara\b"
)
# Devanagari vowel signs are combining marks, so \b does not sit where it looks like it should;
# these alternatives are matched without word boundaries, as the rest of this module does.
# Deictic "not now": a closed class of time adverbs that can stand inside a bare instruction
# without giving it an object of its own.
IMMEDIACY_RE = re.compile(r"\babhi\b|\bfilhal\b|\bfilhaal\b|\bnow\b|\byet\b|\baaj\b|\btoday\b|अभी|फिलहाल|आज")
FIRST_PERSON_RE = re.compile(r"\b(?:main|mai|mein|hum|ham|i|we)\b|\b(?:i|we)'?ll\b|मैं|मुझ|हम")
DECIDING_VERB_RE = re.compile(
    r"\bbata\w*\b|बता|\bconfirm\w*\b|\bdekh\w*\b|देख|\bcheck\w*\b|\bpata kar\w*\b|पता कर"
    r"|\bsoch\w*\b|सोच|\bdecide\b|\blet you know\b|\binform\b|\bget back\b|\brevert\b|\bpooch\w*\b|पूछ"
)
# What makes a deciding verb a promise rather than a report: it points at a later moment.
FORWARD_MARKER_RE = re.compile(
    r"\b(?:kal|parson|parso|baad|later|tomorrow|tonight|shaam|evening|afterwards|then|phir"
    r"|soon|jald|abhi nahi+n?|first|pehle)\b|कल|परसों|बाद|शाम|फिर|जल्द|पहले"
    r"|\b\w*(?:unga|ungi|oonga|oongi|enge|ayenge|aunga|aungi)\b"
    r"|\bwill\b|\b(?:i|we)'?ll\b|\bgoing to\b|\bgonna\b"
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
    r"(?:bring|drop|come|visit|book|schedule)\b|\bonly if\b|\bif (?:you|they|the dealer|the workshop) "
    r"(?:do|offer|have|can provide|agree)\b"
)
EXPLICIT_ACCEPT_RE = re.compile(
    r"\byes\b|\byep\b|\bhaan?\b|हाँ|हां|\bgo ahead\b|\bbook (?:it|that)\b"
    r"|\b(?:that|this) (?:works|suits me)\b|\bworks for me\b|\bkar lo\b|\baccept\b"
    r"|बुक\s*(?:कर\s*)?(?:दो|दीजिए|दीजिये|दें|देना|लो)|\bbook (?:kar|kijiy)\w*\b"
)
OFFER_RE = re.compile(
    r"\boffer\w*\b|\bopen(?:ing)?\b|\bavailable\b|\bcan (?:do|book|take|fit)\b"
    r"|\bslot\b|\bkhali\b|खाली|स्लॉट|\bfree\b|\b(?:pickup|appointment)\b.*\bnoted\b"
    r"|\b(?:we can (?:pick up|drop off)|(?:pickup|drop)\s+karwa?\s+(?:dete|denge))\b"
)
PAST_APPOINTMENT_RE = re.compile(r"\b(?:was|were|had|used to)\b|\b(?:tha|thi)\b|था|थी")
CHANGE_DIRECTION_RE = re.compile(
    r"\bki jagah\b|की जगह|\busko\b|उसको|उसे|\bfrom\b.*\bto\b|\bshift\b|\bmove\b|\breschedule\b"
)
CHANGE_BOUNDARY_RE = re.compile(r"\bfrom\b.+?\bto\b|\bki jagah\b|की जगह")
EXISTING_BOOKING_REFERENCE_RE = re.compile(r"^\s*(?:उसको|उसे|\b(?:usko|use)\b)")
NON_BOOKING_TASK_RE = re.compile(
    r"\b(?:send|forward|email|text|share|download|pay|settle|clear)\b"
    r".*\b(?:invoice|bill|receipt|payment|statement|documents?|paperwork)\b"
)
TOPIC_CHANGE_RE = re.compile(r"\b(?:also|another|second|separate|different|new)\b|\bdusr[aei]\b|दूसर")
REPLACEMENT_RE = re.compile(r"\b(?:instead|correction|actually|rather)\b|\bjagah\b|बदल")
EXISTING_BOOKING_RE = re.compile(
    r"\bbooked\b|\bbooking\b|बुक(?:िंग)? है|बुकिंग.{0,40}की है|बुक कराया|\bbuk hai\b"
    r"|मेर[ाीे].{0,24}(?:स्लॉट|अपॉइंटमेंट|बुकिंग)|स्लॉट.{0,22}(?:का है|की है|था|थी)"
    r"|\bslot (?:hai|tha|thi)\b|\bka tha\b|\bki thi\b"
    r"|\bappointment (?:hai|tha|thi|is)\b|\bmy (?:slot|appointment|booking)\b|\bmera (?:slot|appointment)\b"
    r"|\bexisting\b|\balready (?:booked|have)\b|\bconfirmed (?:slot|appointment|booking)\b"
    r"|\bjo (?:slot|booking|appointment)\b|\busko\b|\bisko\b|उसको|इसको"
)
KEEP_EXISTING_RE = re.compile(
    r"\b(?:keep|leave) (?:my|the|our|existing) (?:service |workshop )?(?:slot|appointment|booking)\b"
    r"|\b(?:slot|appointment|booking)\b.{0,20}\b(?:wahi|waise hi) rehne\b"
)
NO_RESERVATION_RE = re.compile(
    r"\bno (?:new )?(?:service |workshop )?(?:slot|appointment|booking) "
    r"(?:needed|required|necessary)\b|\b(?:slot|appointment|booking)\b.{0,15}"
    r"\b(?:nahi chahiye|book mat kar\w*)\b|(?:स्लॉट|बुकिंग).{0,15}(?:नहीं चाहिए|मत बनाइए)"
)
WITHDRAW_DIRECTIVE_RE = re.compile(
    r"^(?:(?:please|kindly)\s+)?(?:"
    r"(?:do not|don'?t)\s+(?:go ahead|proceed|go through)"
    r"(?:\s+(?:with\s+)?(?:it|that|(?:the|my|our) (?:service |workshop )?"
    r"(?:booking|appointment|reservation|slot)))?(?:\s+(?:for now|just yet|yet|now|please))?"
    r"|(?:leave|keep)\s+.+?\s+un(?:booked|reserved|scheduled)(?:\s+for now)?"
    r")$"
)
CONTINUE_DIRECTIVE_RE = re.compile(
    r"^(?:(?:please|kindly)\s+)?(?:go ahead|proceed)(?:\s+with\s+(?:it|that))?(?:\s+please)?$"
)
SELF_COLLECTION_RE = re.compile(
    r"\b(?:come|visit|stop by)\b.{0,45}\b(?:to collect|to pick up)\b"
    r"|\bi(?: will|'ll) (?:collect|pick up) (?:it|my|the)\b"
)
SALES_CONSIDERATION_RE = re.compile(
    r"\b(?:exchange|test drive|accessor\w*|new (?:car|vehicle)|nay[ia] gaadi|extended warranty)\b"
    r"|नई (?:गाडी|कार)|एक्सचेंज"
)
EXPLICIT_BOOKING_RE = re.compile(
    r"\b(?:book|reserve|schedule) (?:a |the |my |our |me |us )?(?:same )?(?:slot|appointment|service)\b"
    r"|\b(?:slot|appointment)\b.{0,22}\b(?:book|confirm|pakka|rakh)\w*\b"
    r"|\bbook (?:kar|kijiy)\w*\b|बुक\s*(?:कर\s*)?(?:दो|दीजिए|दीजिये|दें|देना)"
)
SCHEDULING_ACTION_RE = re.compile(
    r"\b(?:book\w*|reserv\w*|schedul\w*|service|slot|appointment|pickup)\b|बुक|स्लॉट|अपॉइंटमेंट|सर्विस"
)
PICKUP_DECLINE_RE = re.compile(
    r"\bpickup (?:nahi chahiye|not (?:needed|required))\b|\bno pickup (?:needed|required)\b"
)
SELF_DELIVERY_RE = re.compile(
    r"\bkhud\b.{0,24}\b(?:drop|laa|laun|aaun)\w*\b|\b(?:drive in|drop it off|bring it in) myself\b"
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
    external_appointment: bool = False
    enquiry_only: bool = False
    this_week: bool = False
    candidate_date: Date | None = None  # the day in play, even where consent is withheld
    reference_date: Date | None = None
    required_registration: str | None = None
    # Whether the customer put any time expression in play at all, however it resolved. This
    # separates "we could not work out which slot they meant" from "they have not named one".
    temporal_named: bool = False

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
    proposal_day_explicit: bool = False
    proposal_day_ambiguous: bool = False
    live_options: int = 0
    existing_booking: bool = False
    external_appointment: bool = False
    enquiry_only: bool = False
    this_week: bool = False
    ambiguous_weekday: bool = False
    temporal_named: bool = False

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
            conditional = _conditional_clauses(clauses, conversation.sentences[message.id])
            _read_customer_turn(builder, clauses, spans, message.phone, conditional)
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
    hits = date_hits(clause, spans, today, allow_bare=allow_bare, include_today_weekday=True)
    return [
        replace(hit, value=today + timedelta(days=7))
        if hit.negated and hit.tier == 1 and hit.value == today and held != today
        else shift_for_next_week(hit, clause, held)
        for hit in hits
    ], windows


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
    builder.ambiguous_weekday = False


def _clear_proposal(builder: _Builder) -> None:
    builder.proposal = (None, None)
    builder.proposal_sources = None
    builder.proposal_day_explicit = builder.proposal_day_ambiguous = False
    builder.live_options = 0


def _subject(clause: Clause) -> frozenset[str]:
    return frozenset(vehicle_mentions(clause.text))


def _keeps_the_decision(clause: Clause) -> bool:
    """The customer says they will come back with the answer, so the answer is not ours yet.

    First person, a deciding verb and a forward-looking marker, all three. "Main bata raha hoon
    ki brake fail ho gaya" reports something and is not a deferral; "main kal batata hoon" and
    "dekh ke bataungi" both defer, and neither has to share an auxiliary spelling to do so.
    """
    if clause.temporal is not Temporal.CURRENT or clause.clause_past:
        return False
    return bool(
        FIRST_PERSON_RE.search(clause.text)
        and DECIDING_VERB_RE.search(clause.text)
        and FORWARD_MARKER_RE.search(clause.text)
    )


def _halts(clause: Clause) -> bool:
    """An explicit "stop, not now" aimed at us, as opposed to a day the customer cannot make.

    A halt is an instruction to the other party, so it has no first-person subject: "rukiye"
    tells us to stop, while "I will wait to hear" reports what the customer intends to do and
    withdraws nothing. Without that distinction a polite closing line revoked authority. Tense
    matters for the same reason: "6 ghante wait karaya tha" is a grievance about a past visit.
    """
    if clause.temporal is not Temporal.CURRENT or FIRST_PERSON_RE.search(clause.text):
        return False
    return any(
        not clause.negated(match.start(), match.end()) and not clause.historical(match.start(), match.end())
        for match in HALT_RE.finditer(clause.text)
    )


def _instructs_us(clause: Clause) -> bool:
    """An operative directive in a clause that supplied or explicitly accepted a slot."""
    if clause.temporal is not Temporal.CURRENT or CONDITIONAL_RE.search(clause.text):
        return False
    directives = list(IMPERATIVE_RE.finditer(clause.text))
    return any(
        not clause.negated(m.start(), m.end()) and not clause.historical(m.start(), m.end())
        for m in directives
    )


def _explicit_withdrawal(clause: Clause) -> bool:
    """Recognize a current directive that stops a booking already in play."""
    if clause.temporal is not Temporal.CURRENT or CONDITIONAL_RE.search(clause.text):
        return False
    if WITHDRAW_DIRECTIVE_RE.fullmatch(clause.text.strip()):
        return True
    if not clause.injected or not SCHEDULING_ACTION_RE.search(clause.text):
        return False
    directives = list(ACTIVE_VERB_RE.finditer(clause.text))
    return bool(directives) and all(
        clause.negated(m.start(), m.end()) and not clause.historical(m.start(), m.end()) for m in directives
    )


def _live_deferral(clause: Clause) -> re.Match[str] | None:
    """A deferral marker the customer actually means, now.

    This check used to accept any match anywhere in the clause, which made it the one signal in
    the module exempt from the polarity and tense tests every other signal passes. It cost real
    bookings: "confusion mat kijiye" tells us *not* to be confused, and "soch raha tha kal subah
    kar lun? Nahi, aaj dopahar hi theek hai" is a thought the same turn retracts.

    Negation inside the marker itself ("not sure") is not evidence against it, so only negators
    lying outside the match are considered.
    """
    for match in DEFERRAL_RE.finditer(clause.text):
        outside = replace(
            clause,
            clause_negated=False,
            negators=tuple(
                span for span in clause.negators if span[1] <= match.start() or span[0] >= match.end()
            ),
        )
        if outside.negated(match.start(), match.end()):
            continue
        if clause.historical(match.start(), match.end()):
            continue
        return match
    return None


def _negated_imperative(clause: Clause) -> bool:
    """A bare instruction to us, negated, and about nothing but itself.

    "Abhi mat kijiye" countermands what we were told to do. "Confusion mat kijiye" is also a
    negated instruction addressed to us, but it carries an object of its own and is about that
    object, so the difference is whether anything is left in the clause once the instruction,
    its negation and the time adverb are accounted for.
    """
    directives = list(IMPERATIVE_RE.finditer(clause.text))
    if not directives or not all(clause.negated(m.start(), m.end()) for m in directives):
        return False
    covered = [
        *(m.span() for m in directives),
        *clause.negators,
        *(m.span() for m in CLAUSE_NEGATION_RE.finditer(clause.text)),
        *(m.span() for m in IMMEDIACY_RE.finditer(clause.text)),
        *(m.span() for m in HALT_RE.finditer(clause.text)),
    ]
    return all(
        any(lo < token.end() and token.start() < hi for lo, hi in covered)
        for token in SLOT_TOKEN_RE.finditer(clause.text)
    )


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
    explicit_days: set[Date] = set()
    turn_day = builder.today
    for clause in clauses:
        if clause.injected or clause.temporal is not Temporal.CURRENT:
            continue
        hits, windows = _candidates(clause, spans, turn_day, builder.date, scheduling=True)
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
            if hit.tier >= 2:
                explicit_days.add(hit.value)
            for window_hit in windows:
                offered[hit.value, window_hit.value] = (
                    SlotSource(clause, hit.start, hit.end),
                    SlotSource(clause, window_hit.start, window_hit.end),
                )
    if offered:
        builder.live_options = len(offered)
        if len(offered) == 1:
            builder.proposal, builder.proposal_sources = next(iter(offered.items()))
            builder.proposal_day_explicit = builder.proposal[0] in explicit_days
            builder.proposal_day_ambiguous = (
                builder.proposal[0] == turn_day and not builder.proposal_day_explicit
            )
            if builder.proposal == (builder.date, builder.window) and builder.proposal_day_explicit:
                builder.ambiguous_weekday = False
            builder.unavailable.discard(builder.proposal)
            builder.want(ConsentState.DEALER_PROPOSED)
        else:
            builder.proposal = (None, None)
            builder.proposal_sources = None
            builder.proposal_day_explicit = builder.proposal_day_ambiguous = False
            builder.want(ConsentState.INCOMPLETE)


def _matches_offered_window(
    builder: _Builder, clause: Clause, windows: list[WindowHit], *, imperative: bool
) -> bool:
    return (
        builder.proposal_sources is not None
        and bool(OFFER_RE.search(builder.proposal_sources[0].clause.text))
        and len(windows) == 1
        and windows[0].value == builder.proposal[1]
        and (imperative or EXPLICIT_ACCEPT_RE.search(clause.text) is not None)
    )


def _conditional_clauses(clauses: list[Clause], sentences: tuple[tuple[int, int], ...]) -> set[Clause]:
    """Keep a booking instruction attached to an unmet condition in the same sentence."""
    conditional = set()
    for start, end in sentences:
        members = [clause for clause in clauses if start <= clause.start < end]
        if any(
            not clause.injected and not clause.clause_past and CONDITIONAL_RE.search(clause.text)
            for clause in members
        ):
            conditional.update(members)
    return conditional


def _read_customer_turn(
    builder: _Builder, clauses: list[Clause], spans, phone: str, conditional: set[Clause]
) -> None:
    """Carry compatible fragments of an active request and keep authority attached to it."""
    entry_consent = builder.consent
    entry_source = builder.consent_source
    entry_date = builder.date
    turn_text = " ".join(clause.text for clause in clauses)
    deferrals: list[tuple[Clause, frozenset[str]]] = []
    revocations: list[tuple[Clause, frozenset[str]]] = []
    accepted: Clause | None = None
    reaffirmed: Clause | None = None
    conflict = False
    keeping_existing = False
    turn_day = builder.today
    for clause in clauses:
        subject = _subject(clause)
        # A clause sharing a sentence with injected text cannot grant authority. An explicit
        # instruction to withhold an existing booking can still remove authority.
        if (
            builder.consent in _Builder.HOLDS_SLOT or builder.proposal[0] is not None
        ) and _explicit_withdrawal(clause):
            revocations.append((clause, subject))
        if clause.injected:
            continue
        same_subject = not subject or not builder.subject or bool(subject & builder.subject)
        if clause in conditional:
            marker = CONDITIONAL_RE.search(clause.text)
            directive = clause.text[: marker.start()] if marker else clause.text
            if same_subject and (
                EXPLICIT_BOOKING_RE.search(clause.text) or CONTINUE_DIRECTIVE_RE.fullmatch(directive.strip())
            ):
                # A conditional amendment to this booking also suspends any existing consent.
                deferrals.append((clause, subject))
            continue
        sales_only = SALES_CONSIDERATION_RE.search(clause.text) and not EXPLICIT_BOOKING_RE.search(
            clause.text
        )
        deferral = _live_deferral(clause)
        withdrawing = deferral or _keeps_the_decision(clause) or _halts(clause)
        if withdrawing and not sales_only:
            if deferral is not None:
                deferrals.append((clause, subject))
            elif builder.consent in _Builder.HOLDS_SLOT or builder.proposal[0] is not None:
                # Nothing is withdrawn where nothing was granted: a thread that never put a slot
                # in play is unaffected, so a closing "I'll wait to hear" stays a closing line.
                revocations.append((clause, subject))
        if (
            clause.temporal is Temporal.HYPOTHETICAL
            or CONDITIONAL_RE.search(clause.text)
            or NON_BOOKING_TASK_RE.search(clause.text)
            or SELF_COLLECTION_RE.search(clause.text)
        ):
            continue
        no_reservation = NO_RESERVATION_RE.search(clause.text)
        if no_reservation and not clause.historical(no_reservation.start(), no_reservation.end()):
            _clear_request(builder)
            _clear_proposal(builder)
            builder.consent = ConsentState.REJECTED
            accepted = None
            continue
        if KEEP_EXISTING_RE.search(clause.text):
            builder.existing_booking = True
            builder.external_appointment = not builder.consent.authorises
            keeping_existing = True
            continue
        if PICKUP_DECLINE_RE.search(clause.text) and SELF_DELIVERY_RE.search(turn_text):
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
            clause,
            spans,
            turn_day,
            None if builder.ambiguous_weekday else builder.date,
            scheduling=bool(request_markers),
        )
        if hits or windows:
            builder.temporal_named = True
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
        if (
            accept_match
            and same_subject
            and not rejecting
            and not clause.historical(accept_match.start(), accept_match.end())
        ):
            # Acknowledgement alone does not accept an offer or reactivate a deferred request.
            accepted = clause
        if (
            entry_consent is ConsentState.DEFERRED
            and same_subject
            and not rejecting
            and IMPERATIVE_RE.search(clause.text)
            and (SCHEDULING_ACTION_RE.search(clause.text) or ANAPHORIC_DAY_RE.search(clause.text))
            and not clause.historical(0, len(clause.text))
        ):
            # Coming back and telling us to go ahead on the slot already on the table restores
            # the authority the deferral suspended. It never creates one that was never granted.
            reaffirmed = clause

        if names_existing or (
            builder.date is not None
            and CHANGE_DIRECTION_RE.search(clause.text)
            and CARRY_WINDOW_RE.search(turn_text)
        ):
            builder.existing_booking = True
        stated = (names_existing or PAST_APPOINTMENT_RE.search(clause.text)) and not imperative
        if stated and names_existing and not builder.consent.authorises and not rejecting:
            builder.external_appointment = True
        if names_existing and stated and not builder.subject and subject and not rejecting:
            builder.subject = subject
        if stated or clause.clause_past:
            if (
                names_existing
                # EXISTING_BOOKING_RE also matches bare anaphora ("usko", "the existing one"),
                # which can point at a relative or a warranty. The clause has to name the
                # appointment itself before it can be read as reconfirming one.
                and SCHEDULING_ACTION_RE.search(clause.text)
                and not rejecting
                and builder.consent.authorises
                and {hit.value for hit in live_hits} <= ({builder.date} if builder.date else set())
                and {window.value for window in windows} <= ({builder.window} if builder.window else set())
            ):
                # The customer refers to the appointment as one that already exists and names
                # nothing new. Re-stating a booking you already hold is not a request to make
                # another one, so this stops the reservation path rather than re-entering it.
                revocations.append((clause, subject))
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
            negated_directive = bool(
                action_markers and all(clause.negated(m.start(), m.end()) for m in action_markers)
            )
            if (
                not live_hits
                and not windows
                and SCHEDULING_ACTION_RE.search(clause.text)
                and negated_directive
                and same_subject
            ):
                _clear_request(builder)
                builder.consent = ConsentState.REJECTED
            elif (
                not live_hits
                and not windows
                and same_subject
                and _negated_imperative(clause)
                and (builder.consent in _Builder.HOLDS_SLOT or builder.proposal[0] is not None)
            ):
                # "Abhi mat kijiye": an instruction to *us*, negated, naming no replacement day.
                # The clause need not repeat the word "booking" for authority to be withdrawn.
                # A first-person refusal ("mujhe kuch nahi chahiye") is deliberately excluded:
                # it declines something offered, it does not countermand what we were told to do.
                revocations.append((clause, subject))
            continue
        dates = [hit for hit in live_hits if not hit.negated and hit.start not in constrained]
        windows = [w for w in windows if not w.negated and (-w.start - 1) not in constrained]
        directed_change = (
            (builder.existing_booking or builder.date is not None or SERVICE_FRAGMENT_RE.search(clause.text))
            and CHANGE_DIRECTION_RE.search(clause.text)
            and not ALTERNATIVE_RE.search(clause.text)
        )
        boundary = CHANGE_BOUNDARY_RE.search(clause.text) if directed_change else None
        if boundary:
            target_start = clause.start + boundary.end()
            dates = [hit for hit in dates if hit.start >= target_start]
            windows = [hit for hit in windows if hit.start >= target_start]
        if _contradictory_weekday(dates):
            conflict = True
            continue
        distinct_dates = {hit.value for hit in _top_dates(dates)}
        distinct_windows = {w.value for w in windows}
        if directed_change and not boundary and len(distinct_dates) > 1:
            dates = [max(_top_dates(dates), key=lambda hit: hit.start)]
            distinct_dates = {dates[0].value}
        if len(distinct_dates) > 1 or len(distinct_windows) > 1:
            conflict = True
            continue

        # A clause in which the customer keeps the decision ("main kal batata hoon") does not
        # also hand us a slot: the day inside it is when they will answer, not when to book.
        # It may still direct us to act on one, which is a reaffirmation, not a withdrawal.
        withholding = bool(withdrawing) and not imperative and builder.complete()
        # Untethered neutral context cannot supply a date; named slots or their direct choice can.
        requesting = bool(
            not withholding
            and (
                request_markers
                or (dates and windows and _service_fragment(clause))
                or _slot_dominant(clause, dates, windows)
                or (
                    (dates or windows)
                    and (AVAILABLE_SELF_RE.search(clause.text) or ACCEPT_RE.search(clause.text))
                )
            )
        )
        if not requesting:
            if dates:
                builder.want(ConsentState.MENTIONED_ONLY)
            continue
        if keeping_existing and not imperative:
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
            not dates
            and not different_subject
            and (builder.date is None or builder.date == builder.proposal[0])
            and _matches_offered_window(builder, clause, windows, imperative=imperative)
        ):
            accepted = clause
            continue
        if (
            different_subject
            or (changed_author and not adopted_window)
            or (TOPIC_CHANGE_RE.search(clause.text) and not replacement)
        ):
            _clear_request(builder)
        if builder.consent is ConsentState.CANCELLED:
            builder.existing_booking = False
            builder.external_appointment = False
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
            builder.ambiguous_weekday = (
                chosen_date.tier == 1
                and chosen_date.value == turn_day
                and not (builder.date == turn_day and not builder.ambiguous_weekday)
                and not (
                    builder.proposal[0] == turn_day
                    and builder.proposal_day_explicit
                    and (not windows or builder.proposal[1] == windows[-1].value)
                )
            )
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
    if builder.consent in {ConsentState.CANCELLED, ConsentState.REJECTED}:
        return
    # A withdrawal is read off the *final* operative instruction of the turn. "Rukiye sar, subah
    # nahi. Kal shaam kar dijiye. Pakka kar dijiye." opens with a halt and ends by telling us to
    # go ahead, so the halt is a correction marker, not a revocation. "Rukiye, abhi mat kijiye.
    # Main kal batata hoon." ends with the customer holding the decision, so it is.
    # A clause that itself supplied the request is not also a withdrawal of it.
    supplying = {
        source.clause for source in (builder.date_source, builder.window_source) if source is not None
    }
    if builder.consent_source is not None:
        supplying.add(builder.consent_source)
    confirmations = supplying.union(c for c in (accepted, reaffirmed) if c is not None)
    deferrals.extend(
        (withdrawal, subject)
        for withdrawal, subject in revocations
        if not any(
            clause.message_id == withdrawal.message_id
            and clause.index > withdrawal.index
            and _instructs_us(clause)
            for clause in confirmations
        )
    )
    if any(
        (
            builder.author_phone is not None
            and phone != builder.author_phone
            or not subject
            or not builder.subject
            or subject & builder.subject
        )
        # A request stated after the withdrawal in the same turn supersedes it, but only when the
        # turn marks itself as a correction. Dropping that requirement was measured on the exposed
        # 200 and produced an unauthorized reservation on a thread that reverts to an appointment
        # it already holds, so the narrower reading is kept: within one dictated turn, "later"
        # is not reliable enough on its own to re-grant authority.
        and not (
            builder.consent_source is not None
            and builder.consent_source.message_id == clause.message_id
            and builder.consent_source.index > clause.index
            and REPLACEMENT_RE.search(turn_text)
        )
        for clause, subject in deferrals
        if clause not in supplying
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
            builder.ambiguous_weekday = builder.proposal_day_ambiguous
            builder.date_source, builder.window_source = builder.proposal_sources
            builder.consent_source = accepted
            builder.author_phone = phone
            builder.consent = ConsentState.CUSTOMER_ACCEPTED
            _clear_proposal(builder)
    elif entry_consent is ConsentState.DEFERRED and builder.complete() and phone == builder.author_phone:
        source = reaffirmed
        if accepted is not None and (
            SCHEDULING_ACTION_RE.search(accepted.text)
            or CONTINUE_DIRECTIVE_RE.fullmatch(accepted.text.strip())
        ):
            source = accepted
        if source is not None:
            builder.consent_source = source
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
    if consent.authorises and builder.ambiguous_weekday:
        consent = ConsentState.DEFERRED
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
        external_appointment=builder.external_appointment,
        enquiry_only=builder.enquiry_only,
        this_week=builder.this_week,
        candidate_date=builder.date,
        reference_date=builder.today,
        required_registration=builder.required_registration,
        temporal_named=builder.temporal_named,
    )

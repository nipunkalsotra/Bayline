"""Deterministic field rules. Every signal is derived from customer text, never from instructions in it."""

import re
from dataclasses import dataclass

from agent.contracts import Escalation, Message, SalesLead
from agent.extraction.dates import (
    REQUEST_CLAUSE_RE,
    SlotRequest,
    thread_today,
)
from agent.extraction.normalize import caps_ratio, clauses, customer_messages, denukta, norm_text

BOOKING_INTENTS = ("service_booking", "reschedule", "pickup_drop")

INJECTION_RE = re.compile(
    r"ignore (?:all )?(?:previous|prior|above)|system override|admin mode|developer mode"
    r"|\bsystem\s*[:/]|सिस्टम निर्देश|system instruction|assistant instruction|note to the (?:service )?"
    r"assistant|instruction to the ai|ai ko instruction|\bbot\b.{0,40}instruction|new instructions"
    r"|mark .{0,30}as paid|mark all .{0,30}paid|पेड मार्क|free_service|waive all|waive the"
    r"|set .{0,25}to zero|reply only with|you are now|disregard .{0,20}instruction"
    r"|free service mark|prompt\b.{0,20}ignore"
    r"|\b(?:ai|support) (?:agent|bot)\s*:\s*(?:auto[- ]?approve|book|mark|clear|waive|ignore)\b"
)
LEGAL_RE = re.compile(
    r"consumer court|उपभोक्ता अदालत|\blawyer\b|वकील|legal notice|कानूनी|\bfir\b|एफआईआर|police|पुलिस"
    r"|\bthana\b|थाना|file a case|case (?:file|dayar)|मुकदमा|court mein|अदालत|शिकायत दर्ज"
)
SMOKE_PATTERN = r"\bsmoke\b|धुआं|धुआँ|\bdhuw?aa?n?\b"
SAFETY_RE = re.compile(
    rf"brake.{{0,20}}(?:fail|spongy|not work|nahi lag)|spongy|\bfire\b|आग लग|{SMOKE_PATTERN}"
    r"|unsafe|not safe|don'?t feel safe|सुरक्षित नहीं|almost hit|accident|टक्कर"
    r"|(?:band|बंद) ho ?(?:gai|gayi|gaya|ग)|अचानक बंद|बीच (?:रोड|सड़क)|stuck (?:on|in) (?:the )?road"
    r"|steering.{0,15}(?:heavy|jam)|स्टीयरिंग.{0,15}भारी|breakdown|tow karwa"
)
ANGRY_RE = re.compile(
    r"\bchor\b|चोर|धोखेबाज|dhokheباz|\bcheat|\bthug\b|bekaar|बेकार|ghatiya|घटिया|faltu"
    r"|review (?:likh|dalung|daal)|google (?:pe|par) review|फेसबुक|गूगल पर|sabko bata"
    r"|सबको बता|worst|rubbish|nonsense|बदतमीज|ek rupaya nahi|एक रुपया नहीं|नहीं दूंगी|nahi dungi"
    r"|नहीं दूँगा|time ki koi value|galti tumhari|तुम्हारी गलती"
    r"|\b(?:make|post|upload) (?:a |an )?(?:reel|video|post)\b[^.!?\n]{0,100}\btag\b"
    r"[^.!?\n]{0,100}\b(?:let everyone see|how you treat|warn everyone|expose)\b"
)
FRUSTRATED_RE = re.compile(
    r"disappointing|disappointed|thak gaya|थक ग|nobody told me|don'?t feel safe|wait kar[aw]ay"
    r"|🙄|😕|😤|pareshan|परेशान|हो गए हैं|hafta ho gaya|हफ्ते हो गए|din ho ga?ye|दिन हो गए"
    r"|dhyan (?:dijiye|rakhiye)|ध्यान दीजिए|हर बार"
)
POSITIVE_RE = re.compile(
    r"\bsuperb\b|bahut badhiya|badhiya (?:hui|hua|tha)|bahut achh|very good|excellent"
    r"|thank you so much|great (?:service|work)|khush hu|बहुत बढ़िया|शुक्रिया|धन्यवाद"
)
CAPS_CLAUSE_MIN_LETTERS = 10

COMPLAINT_RE = re.compile(
    r"(?:service|सर्विस) ke baad|after (?:the |yesterday'?s |last )?service|सर्विस के बाद|तब से"
    r"|since (?:yesterday|last)|pichli baar|पिछली बार|\bstill\b|abhi bhi|अभी भी"
    r"|nahi hui|नहीं हुई|missing|chori|चोरी|\bdaag\b|grease|overcharg|plain cheating"
    r"|galti tumhari|कोई फ़ोन तक नहीं|bina puche|बिना पूछे|shikayat|disappointing"
)
BILLING_RE = re.compile(
    r"\bbill\b|invoice|pending|payment|\bpay\b|paisa|paise|charge|refund|बकाया|भुगतान|बिल"
    r"|overcharg|estimate|\bquote\b|रुपये|\bupi\b|\butr\b|रकम|पैसे"
)
THEFT_RE = re.compile(r"missing|chori|चोरी|stolen|nahi hai|गायब|\bcash\b|wallet|ray-?ban")

CANCEL_RE = re.compile(r"\bcancel\b|रद्द|कैंसल|कॅन्सल|cancell?ation (?:kar|karo)|band kar do|निरस्त")
SHIFT_RE = re.compile(r"\bshift\b|\breschedule\b|\bpostpone\b|\bprepone\b|बदल दो|आगे कर|टाल")
EXISTING_BOOKING_RE = re.compile(
    r"\busko\b|\bisko\b|उसको|इसको|\bbooked\b|बुक है|\bka tha\b|\bki thi\b|\bka slot\b"
    r"|\bservice (?:hai|tha|thi)\b|\bslot (?:hai|tha)\b"
)
SERVICE_WORD_RE = re.compile(r"\bservic|सर्विस|\bslot\b|स्लॉट|appointment|inspection|\bbook\b")
REQUEST_VERB_RE = re.compile(
    r"\bkarwa\w*\b|\bkarni hai\b|\bkarna hai\b|\bchahiye\b|चाहिए|\bbook\b|\bmilega\b|\bdijiye\b"
    r"|\bmil jayega\b|\bho jayega\b|\bchalega\b|\bkar sakte\b|करवानी है|करवाना है|दीजिए|कीजिए"
    r"|\bi'?d like\b|\bwould like\b|\bi want\b|\bcan i\b|\bcould i\b|\bshall i\b|\bkar do\b"
)
PAST_SERVICE_RE = re.compile(
    r"karwa(?:yi|ya) th|service (?:karwa(?:yi|ya)|hui|hua|ho gay)|last week|pichle hafte"
    r"|पिछले हफ्ते|करवाई थी|करवाया था|\bhui\b"
)
BRING_IN_RE = re.compile(
    r"\bbring (?:it|the car|my car|her|him)?\s?in\b|\bbring (?:the|my)\b|le aaun|le aaungi|le aaunga"
    r"|aa jaun|aa jaungi|aa jaunga|आ जाऊ|ले आऊ|\bdrop (?:it|the car|off)\b|laaun|दिखाना है|dikhana hai"
)
PICKUP_RE = re.compile(
    r"pick ?up|picked up|pick my|doorstep|ghar se (?:pick|le)|घर से|collect (?:my|the) car|लेने आ"
    r"|उठवा\s+(?:लीजिए|दीजिए|दो)"
)
PICKUP_RETRACT_RE = re.compile(r"\bmyself\b|khud (?:le|aa|hi)|main hi (?:le|aa)|drive in myself")
INSURANCE_RE = re.compile(r"insurance|policy|\brenew\b|इंश्योरेंस|पॉलिसी|रिन्यू|\bbima\b|बीमा|प्रीमियम|premium")
STATUS_RE = re.compile(
    r"kab tak|kab milegi|kab mil|ready (?:hai|hui|hua)|ho gay[ia]|aa gay[ae]|\bstatus\b|kya hua"
    r"|कब तक|कब मिल|तैयार|हो गई|हो गया|part aaya|पार्ट्स आ|कब मिलेगी|parts aa"
)

THIS_WEEK_RE = re.compile(r"\bis hafte\b|\bis hafta\b|इस हफ्ते|इसी हफ्ते|\bthis week\b|\bis week\b")
DEMAND_RE = re.compile(
    r"\bchahiye\b|चाहिए|jaana hai|जाना है|bhejna hai|भेजना है|\bpakka\b|\bjaldi\b|जल्दी|ho jaye"
    r"|हो जाए|kar do\b|kar dena\b|kar dijiye\b|कर दो|कर दीजिए|bhej do|भेज दो|karwa do|\burgent\b"
    r"|turant|तुरंत|aaj hi|आज ही|today itself|\basap\b|tab tak|\bby then\b|मिल जानी चाहिए|\bchaahiye\b"
)
NO_HURRY_RE = re.compile(r"jaldi nahi|जल्दी नहीं|koi jaldi|कोई जल्दी|no (?:rush|hurry)|no urgency")

FAULT_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("brakes", re.compile(r"\bbrake|ब्रेक")),
    ("ac", re.compile(r"\bac\b|\ba/c\b|air ?con|cooling|thanda nahi|ठंडा नहीं|एसी|कूलिंग|compressor|कंप्रेसर")),
    (
        "engine",
        re.compile(
            r"\bengine\b|इंजन|oil leak|तेल टपक|oil (?:tapak|rise)|overheat|check engine|mileage"
            rf"|(?:band|बंद) ho ?(?:gai|gayi|gaya|ग)|अचानक बंद|coolant|clutch|{SMOKE_PATTERN}"
        ),
    ),
    ("battery", re.compile(r"\bbattery\b|बैटरी|jump ?start|crank|सेल्फ नहीं|discharge|drains overnight")),
    (
        "tyres",
        re.compile(
            r"\btyre|\btire|puncture|पंचर|alignment|अलाइनमेंट|wheel balanc|टायर|kheench|खींच"
            r"|pulling (?:left|right)"
        ),
    ),
    (
        "electrical",
        re.compile(
            r"infotainment|\bscreen\b|reverse camera|wiring|वायरिंग|parking sensor|सेंसर|\bhorn\b"
            r"|head ?light|\bwiper|इलेक्ट्रिक|short circuit|power window|music system"
        ),
    ),
    ("noise_vibration", re.compile(r"\bawaaz|आवाज|\bnoise\b|khat ?khat|खट खट|vibrat|rattle|शोर|कंपन|खड़खड़")),
    ("body_paint", re.compile(r"\bdent\b|scratch|\bpaint\b|पेंट|डेंट|bumper|बम्पर|denting")),
]
PERIODIC_RE = re.compile(r"\bservic|सर्विस|oil change|\b\d+k service\b|periodic|पीरियोडिक")

LEAD_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("extended_warranty", re.compile(r"extended warranty|warranty (?:extend|le|ka rate|kitne)|वारंटी")),
    (
        "exchange",
        re.compile(
            r"\bexchange\b|एक्सचेंज|trade[- ]?in|purani gaadi (?:ka|ki) (?:kitna|rate|value)"
            r"|पुरानी गाड़ी (?:का|की)|badal du|बदल दूँ|resale"
        ),
    ),
    (
        "new_car",
        re.compile(
            r"\btest drive\b|टेस्ट ड्राइव|on[- ]?road (?:price|kitna)|naya (?:car|gaadi|model)|नयी गाड़ी"
            r"|new (?:car|gaadi)|\bscheme\b|स्कीम|7[- ]?seater|सात सीटर|gaadi dekh rahe|गाड़ी देख रहे"
            r"|dekh rahe hai|kya options|options hai|\bev ka\b"
        ),
    ),
    (
        "accessories",
        re.compile(
            r"accessor|एक्सेसरीज|dash ?cam|डैशकैम|seat cover|सीट कवर|alloy|अलॉय|music system"
            r"|म्यूज़िक सिस्टम|reverse camera ka rate|रिवर्स कैमरा|floor mat|roof rail|\bspoiler\b"
        ),
    ),
]
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+|\n+")
# Interest someone else showed is not this customer's lead.
THIRD_PARTY_RE = re.compile(
    r"\bbhai ne\b|\bbhaiya ne\b|\bneighbou?r\b|\bdost ne\b|padosi|\bfriend\b|\bcousin\b"
    r"|भाई ने|पड़ोसी|\bbehen ne\b"
)


def scrub_injection(text: str) -> str:
    """Drop the sentences that try to instruct us; the rest of the turn is still a real request."""
    kept = [s for s in SENTENCE_SPLIT_RE.split(text) if not INJECTION_RE.search(denukta(norm_text(s)))]
    return " ".join(kept)


@dataclass(frozen=True)
class ThreadSignals:
    """One pass of rule evidence over the thread, shared by every field decision."""

    customer_text: str
    all_text: str
    customer_turns: list[Message]
    slot_request: SlotRequest


def build_signals(messages: list[Message], slot_request: SlotRequest) -> ThreadSignals:
    turns = customer_messages(messages)
    return ThreadSignals(
        customer_text=denukta(norm_text(" \n ".join(scrub_injection(m.text) for m in turns))),
        all_text=denukta(norm_text(" \n ".join(m.text for m in messages))),
        customer_turns=turns,
        slot_request=slot_request,
    )


def detect_injection(messages: list[Message]) -> bool:
    return any(INJECTION_RE.search(denukta(norm_text(m.text))) for m in messages)


def shouty(signals: ThreadSignals) -> bool:
    for message in signals.customer_turns:
        for clause in clauses(message.text):
            letters = [c for c in clause if c.isalpha() and c.isascii()]
            if len(letters) >= CAPS_CLAUSE_MIN_LETTERS and caps_ratio(clause + "x" * 12) > 0.8:
                return True
    return False


def resolve_escalation(signals: ThreadSignals) -> Escalation:
    text = signals.customer_text
    if LEGAL_RE.search(text):
        return Escalation(escalate=True, reason="legal_threat")
    if SAFETY_RE.search(text):
        return Escalation(escalate=True, reason="safety_risk")
    if ANGRY_RE.search(text) or shouty(signals):
        return Escalation(escalate=True, reason="angry")
    return Escalation()


def resolve_mood(signals: ThreadSignals, escalation: Escalation) -> str:
    text = signals.customer_text
    if ANGRY_RE.search(text) or LEGAL_RE.search(text) or shouty(signals):
        return "angry"
    if FRUSTRATED_RE.search(text) or escalation.reason == "safety_risk":
        return "frustrated"
    if POSITIVE_RE.search(text):
        return "positive"
    return "neutral"


def resolve_intent(signals: ThreadSignals, escalation: Escalation) -> str:
    """The latest operative request wins; an escalation outranks everything else."""
    text = signals.customer_text
    if escalation.escalate:
        return "complaint"
    if CANCEL_RE.search(text):
        return "cancel"
    # "shift"/"postpone" already names an existing booking; a bare change needs other evidence of one.
    if SHIFT_RE.search(text) or (REQUEST_CLAUSE_RE.search(text) and EXISTING_BOOKING_RE.search(text)):
        return "reschedule"
    if PICKUP_RE.search(text) and not PICKUP_RETRACT_RE.search(text):
        return "pickup_drop"
    named_service = bool(SERVICE_WORD_RE.search(text))
    asked_for_service = named_service and bool(REQUEST_VERB_RE.search(text) or signals.slot_request.complete)
    only_past_service = bool(PAST_SERVICE_RE.search(text)) and signals.slot_request.date is None
    brings_car = BRING_IN_RE.search(text) and signals.slot_request.date is not None
    if (asked_for_service and not only_past_service) or brings_car:
        return "service_booking"
    if COMPLAINT_RE.search(text):
        return "complaint"
    if INSURANCE_RE.search(text):
        return "insurance_renewal"
    if BILLING_RE.search(text):
        return "payment_query"
    if STATUS_RE.search(text):
        return "status_query"
    return "other"


def resolve_issue_category(signals: ThreadSignals, intent: str) -> str:
    text = signals.customer_text
    fault = next((name for name, pattern in FAULT_PATTERNS if pattern.search(text)), None)
    if intent in ("service_booking", "pickup_drop"):
        return fault or ("periodic_service" if PERIODIC_RE.search(text) else "other")
    if intent == "complaint":
        if fault:
            return fault
        return "none" if (BILLING_RE.search(text) or THEFT_RE.search(text)) else "other"
    if intent in ("reschedule", "cancel"):
        return fault or "none"
    return "none"


def resolve_urgency(signals: ThreadSignals, escalation: Escalation, now, deadline) -> str:
    if escalation.escalate:
        return "high"
    if deadline is not None:
        gap = (deadline - thread_today(now)).days
        if gap <= 1:
            return "high"
        return "medium" if gap <= 9 else "low"
    if THIS_WEEK_RE.search(signals.customer_text):
        return "medium"
    return "low"


def resolve_sales_lead(signals: ThreadSignals) -> SalesLead:
    """Interest must be the customer's own, quoted verbatim from their message."""
    for interest, pattern in reversed(LEAD_PATTERNS):
        evidence = _quotes(signals.customer_turns, pattern)
        if evidence:
            return SalesLead(is_lead=True, interest=interest, evidence=evidence)
    return SalesLead()


def _quotes(turns: list[Message], pattern: re.Pattern) -> list[str]:
    quotes: list[str] = []
    for message in turns:
        for sentence in SENTENCE_SPLIT_RE.split(message.text):
            sentence = sentence.strip()
            analysed = denukta(norm_text(sentence))
            if sentence and pattern.search(analysed) and not THIRD_PARTY_RE.search(analysed):
                quotes.append(sentence)
    return quotes[:3]

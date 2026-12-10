"""Identity and vehicle resolution from thread evidence plus verified lookup records.

Strong evidence (an explicit registration, a phone that matches a record) can stand alone.
Weak evidence (a family model name, a phonetic plate from a voice note) may only choose among
vehicles a lookup already confirmed, and two records that disagree are a conflict, not a vote.
"""

import itertools
import re
from dataclasses import dataclass, field
from enum import StrEnum

from agent.contracts import Vehicle
from agent.extraction.dates import NUMBER_WORDS as _SPELLED_NUMBERS
from agent.extraction.evidence import Authority, Clause, Conversation, Strength
from agent.extraction.spans import SpanKind, fold

MAX_SPOKEN_VARIANTS = 24

# Canonical dealership models. Distinctive names identify a car on their own; family names and
# ordinary English words only pick among vehicles a verified record already lists.
# fmt: off
DISTINCT_MODELS: dict[str, str] = {
    "creta": "Hyundai Creta", "क्रेटा": "Hyundai Creta",
    "verna": "Hyundai Verna", "वरना": "Hyundai Verna", "वर्ना": "Hyundai Verna",
    "i20": "Hyundai i20", "आई20": "Hyundai i20", "आइ20": "Hyundai i20",
    "seltos": "Kia Seltos", "सेल्टोस": "Kia Seltos",
    "sonet": "Kia Sonet", "सोनेट": "Kia Sonet",
    "hector": "MG Hector", "हेक्टर": "MG Hector",
    "scorpio-n": "Mahindra Scorpio-N",
    "xuv700": "Mahindra XUV700", "xuv 700": "Mahindra XUV700",
    "baleno": "Maruti Baleno", "बलेनो": "Maruti Baleno",
    "brezza": "Maruti Brezza", "ब्रेजा": "Maruti Brezza",
    "dzire": "Maruti Dzire", "desire": "Maruti Dzire", "डिजायर": "Maruti Dzire",
    "nexon": "Tata Nexon", "नेक्सन": "Tata Nexon", "नेक्सॉन": "Tata Nexon",
    "glanza": "Toyota Glanza", "ग्लैंजा": "Toyota Glanza",
    "crysta": "Toyota Innova Crysta",
}
FAMILY_MODELS: dict[str, str] = {
    # A short family name does not fix the variant, and these words have everyday meanings.
    "xuv": "Mahindra XUV700", "एक्सयूवी": "Mahindra XUV700",
    "scorpio": "Mahindra Scorpio-N", "स्कॉर्पियो": "Mahindra Scorpio-N",
    "innova": "Toyota Innova Crysta", "इनोवा": "Toyota Innova Crysta",
    "city": "Honda City", "सिटी": "Honda City",
    "venue": "Hyundai Venue", "वेन्यू": "Hyundai Venue",
    "punch": "Tata Punch", "पंच": "Tata Punch",
    "swift": "Maruti Swift", "स्विफ्ट": "Maruti Swift",
}
_LETTER_WORDS_RAW: dict[str, tuple[str, ...]] = {
    "a": ("A",), "ay": ("A",), "bee": ("B",), "see": ("C",), "cee": ("C",), "dee": ("D",),
    "ee": ("E",), "ef": ("F",), "eff": ("F",), "jee": ("G", "J"), "gee": ("G",),
    "aitch": ("H",), "haitch": ("H",), "eye": ("I",), "jay": ("J",), "kay": ("K",),
    "ke": ("K",), "ka": ("KA", "K"), "el": ("L",), "ell": ("L",), "em": ("M",), "en": ("N",),
    "oh": ("O", "0"), "pee": ("P",), "cue": ("Q",), "queue": ("Q",), "aar": ("R",), "ar": ("R",),
    "ess": ("S",), "es": ("S",), "tee": ("T",), "yu": ("U",), "vee": ("V",), "ex": ("X",),
    "wai": ("Y",), "why": ("Y",), "zed": ("Z",), "zee": ("Z",),
    "के": ("K",), "का": ("KA", "K"), "ए": ("A",), "बी": ("B",), "सी": ("C",), "डी": ("D",),
    "ई": ("E",), "एफ": ("F",), "जी": ("G", "J"), "एच": ("H",), "आई": ("I",), "जे": ("J",),
    "एल": ("L",), "एम": ("M",), "एन": ("N",), "ओ": ("O", "0"), "पी": ("P",), "क्यू": ("Q",),
    "आर": ("R",), "एस": ("S",), "टी": ("T",), "यू": ("U",), "वी": ("V",), "डब्ल्यू": ("W",),
    "एक्स": ("X",), "वाई": ("Y",), "जेड": ("Z",),
}
_DIGIT_WORDS_RAW = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9,
    "जीरो": 0, "वन": 1, "टू": 2, "थ्री": 3, "फोर": 4, "फाइव": 5,
    "सिक्स": 6, "सेवन": 7, "एट": 8, "नाइन": 9,
}
# fmt: on
DISTINCT_MODELS = {fold(k): v for k, v in DISTINCT_MODELS.items()}
FAMILY_MODELS = {fold(k): v for k, v in FAMILY_MODELS.items()}
_LETTER_WORDS = {fold(k): v for k, v in _LETTER_WORDS_RAW.items()}
_NUMBER_WORDS = {fold(k): str(v) for k, v in _DIGIT_WORDS_RAW.items()}
for _word, _value in _SPELLED_NUMBERS.items():
    _NUMBER_WORDS.setdefault(fold(_word), str(_value))

REG_RE = re.compile(r"\b([a-z]{2})[ \-]?(\d{1,2})[ \-]?([a-z]{1,3})[ \-]?(\d{1,4})\b", re.IGNORECASE)
# A dictated plate is rebuilt by concatenation, so there are no word boundaries left to anchor to.
SPOKEN_REG_RE = re.compile(r"([a-z]{2})(\d{1,2})([a-z]{1,3})(\d{1,4})", re.IGNORECASE)
TOKEN_RE = re.compile(r"[ऀ-ॿ]+|[^\W\d_]+|\d+")
MODEL_WORD_RE = re.compile(r"[ऀ-ॿ]+|[a-z]+ ?\d{2,3}|[a-z]+-[a-z0-9]+|[a-z0-9]+")
# A model named inside one of these is not the car coming in for service.
NOT_THE_SUBJECT_RE = re.compile(
    r"\b(?:is|are) (?:fine|okay|working properly)\b|\b(?:theek|thik|sahi) hai\b|ठीक है"
    r"|\bon[- ]?road\b|\bkitna padega\b"
    r"|\bnay[ia]\b|नय[ाी]|\bnew\b|\btest drive\b|\bscheme\b|\bexchange\b|\bquote\b|\bliya hai\b"
    r"|\blunga\b|\blungi\b|\bsoch\w*\b|\bshowroom\b|\bprice\b|\brate\b|\boptions?\b|\bconsidering\b"
    r"|\bbooking amount\b|\bwaiting period\b|\bdekh rahe\b|\bupgrade\b|\badvertis\w*\b|\boffer\b"
)
VEHICLE_CONTEXT_RE = re.compile(
    r"\bgaadi\b|\bgadi\b|गाडी|गाडी|\bcar\b|\bmy\b|\bmera\b|\bmeri\b|मेरा|मेरी|\bhamari\b|\bvehicle\b"
    r"|\bservic\w*\b|सर्विस|\breg\w*\b|\bnumber\b|\bki\b|\bka\b|\bwali\b|\bwala\b"
)
# A stated name, optionally with a surname. The lead-in is case-insensitive ("My name is ...");
# the name itself must be capitalised, which keeps ordinary words out.
# After an explicit lead-in the first name may be in any case ("my name is rahul"); a surname is
# only taken when capitalised, so "rahul please" is not read as a full name.
_NAME = r"([A-Za-z]{3,16}(?: [A-Z][a-z]{2,15})?)"
_CAP_NAME = r"([A-Z][a-z]{2,15}(?: [A-Z][a-z]{2,15})?)"
NAME_RE = re.compile(
    rf"\b{_CAP_NAME}\s+(?i:here)\b|\b(?i:this is|my name is|mera naam) {_NAME}\b"
    # "I am sure" is not a name; after "I am" only a capitalised word is.
    rf"|\b(?i:i am|i['’]m) {_CAP_NAME}\b"
    rf"|\b(?i:main) {_NAME} (?i:bol)\b|\b{_CAP_NAME} (?i:bol rah[ia])\b"
)


# A dealer turn asking who the customer is, and the bare name a customer gives in reply to it
# ("Swati Patel.", "Ji, Kiran Patel", "It's Arjun Rao"). The reply is only read as a name when it
# directly answers that question, and then lower case counts too ("deepa iyer.").
NAME_QUESTION_RE = re.compile(
    r"\b(?:your|aapka|apka|tumhara)\s+(?:good |full |shubh )?(?:name|naam)\b|आपका\s+(?:शुभ\s+)?नाम"
    r"|\bname,?\s+please\b|\bnaam bata|\bwhat name\b|\bwhose name\b|\bwho (?:am i speaking|is this)\b",
    re.IGNORECASE,
)
_REPLY_FILLER = (
    r"(?i:ji|haan|han|yes|yeah|sure|ok|okay|sir|madam|ma'?am|hi|hello|it'?s|its|this is|i am|i['’]m"
    r"|my name is|mera naam|naam|name is)"
)
# The reply has to be the name itself: "Just a sec." is not a name, "Swati Patel." is.
REPLY_NAME_RE = re.compile(
    rf"^\W*(?:{_REPLY_FILLER}\W+){{0,3}}([A-Za-z][a-z]{{2,15}}(?: [A-Za-z][a-z]{{2,15}})?)"
    r"(?=\s*(?:$|[.,!?;:]|\s(?:here|speaking|ji|sir)\b))"
)
FULL_NAME_RE = re.compile(r"[A-Z][a-z]{2,15} [A-Z][a-z]{2,15}")
# The customer says who they are, so an identity claim exists even when we cannot read the name.
NAME_CLAIM_RE = re.compile(
    r"\b(?:my name is|my name's|mera naam|meraa naam)\b|मेरा (?:शुभ )?नाम", re.IGNORECASE
)
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
NOT_A_NAME = frozenset(
    {
        *("please", "pls", "thanks", "thank", "sorry", "hello", "hi", "sir", "madam", "yes", "sure", "okay"),
        *(
            "book",
            "service",
            "today",
            "tomorrow",
            "morning",
            "evening",
            "afternoon",
            "the",
            "my",
            "our",
            "car",
        ),
        *("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"),
        *("new", "just", "only", "also", "still", "back", "here", "your", "regular", "customer", "owner"),
        *("no", "nope", "nahi", "nahin", "not", "rather", "later", "wait", "sec", "second", "minute"),
    }
)


@dataclass
class IdentityEvidence:
    """What the thread itself claims about who is writing and about which car."""

    phones: list[str] = field(default_factory=list)
    written_regs: list[str] = field(default_factory=list)
    spoken_regs: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    # The customer made an identity claim we could not read: "मेरा नाम दीपा अय्यर है", or a reply to
    # "your name?" in another script. It is unresolved, never evidence of a new customer.
    unparsed_claim: bool = False
    models: list[tuple[str, Strength]] = field(default_factory=list)
    dealer_models: list[str] = field(default_factory=list)
    preferred_models: list[str] = field(default_factory=list)

    @property
    def model_mentions(self) -> list[str]:
        return [model for model, _ in self.models]

    @property
    def strong_models(self) -> list[str]:
        return [model for model, strength in self.models if strength is Strength.STRONG]


def norm_reg(value: str | None) -> str | None:
    return None if value is None else re.sub(r"[\s\-]", "", str(value)).upper()


def norm_phone(value: str) -> str:
    digits = re.sub(r"[\s\-()]", "", fold(value))
    return digits if digits.startswith("+") else "+" + digits


def written_regs(conversation: Conversation, message_id: str) -> list[str]:
    """Registrations written with digits, taken only from spans classified as registrations."""
    view = conversation.views[message_id]
    found = []
    for span in conversation.spans[message_id]:
        if span.kind is not SpanKind.REGISTRATION:
            continue
        match = REG_RE.fullmatch(view.text[span.start : span.end])
        if match:
            found.append(norm_reg("".join(match.groups())))
    return found


def spoken_regs(text: str) -> list[str]:
    """Registrations dictated in a voice note; verify these against lookup before use."""
    found: list[str] = []
    run: list[tuple[str, ...]] = []
    for token in [*(m.group(0) for m in TOKEN_RE.finditer(text)), None]:
        options = None if token is None else _spoken_options(token)
        if options is None:
            found += _regs_from_run(run)
            run = []
        else:
            run.append(options)
    return list(dict.fromkeys(found))


def _spoken_options(token: str) -> tuple[str, ...] | None:
    """Every reading this spoken token could stand for, or None if it is an ordinary word."""
    if token.isdigit():
        return (token,) if len(token) <= 4 else None
    if len(token) == 1 and token.isascii() and token.isalpha():
        return (token.upper(),)
    letter = _LETTER_WORDS.get(token)
    if letter is not None:
        return letter  # ambiguous names such as "jee" carry more than one reading
    number = _NUMBER_WORDS.get(token)
    return (number,) if number is not None else None


def _regs_from_run(run: list[tuple[str, ...]]) -> list[str]:
    if not run:
        return []
    variants = 1
    for options in run:
        variants *= len(options)
    if variants > MAX_SPOKEN_VARIANTS:
        run = [(options[0],) for options in run]
    results: list[str] = []
    for combo in itertools.product(*run):
        results += [norm_reg("".join(m.groups())) for m in SPOKEN_REG_RE.finditer("".join(combo))]
    return results


def collect_evidence(
    conversation: Conversation, *, preferred_clauses: tuple[Clause, ...] = ()
) -> IdentityEvidence:
    """Phones newest first, registrations and models in thread order, dealer mentions apart."""
    customer_ids = [m.id for m in conversation.customer_messages]
    phones: list[str] = []
    for message in reversed(conversation.messages):
        if message.id not in customer_ids:
            continue
        phone = norm_phone(message.phone)
        if phone not in phones:
            phones.append(phone)
    written: list[str] = []
    spoken: list[str] = []
    names: list[str] = []
    unparsed = False
    asked_name = False
    for message in conversation.messages:
        if message.id not in customer_ids:
            asked_name = bool(NAME_QUESTION_RE.search(message.text))
            continue
        found: list[str] = []
        reply = REPLY_NAME_RE.match(message.text) if asked_name else None
        if reply and reply.group(1).split()[0].lower() not in NOT_A_NAME:
            found.append(reply.group(1))
        found += [
            g
            for m in NAME_RE.finditer(message.text)
            for g in m.groups()
            if g and g.split()[0].lower() not in NOT_A_NAME
        ]
        first = re.split(r"[.,!?।\n]", message.text.strip(), maxsplit=1)[0]
        answered_in_other_script = (
            asked_name and bool(DEVANAGARI_RE.search(first)) and len(first.split()) <= 4
        )
        if not found and (NAME_CLAIM_RE.search(message.text) or answered_in_other_script):
            unparsed = True
        names += found
        asked_name = False
        written += [r for r in written_regs(conversation, message.id) if r not in written]
        candidates = spoken_regs(conversation.views[message.id].text)
        spoken += [r for r in candidates if r not in spoken and r not in written]
    return IdentityEvidence(
        phones=phones,
        written_regs=written,
        spoken_regs=spoken,
        names=names,
        unparsed_claim=unparsed,
        models=model_mentions(conversation),
        dealer_models=_dealer_models(conversation),
        preferred_models=list(
            dict.fromkeys(
                model
                for clause in preferred_clauses
                for model, _ in _models_in(clause.text, clause=clause)
                if not NOT_THE_SUBJECT_RE.search(clause.text)
            )
        ),
    )


def model_mentions(conversation: Conversation) -> list[tuple[str, Strength]]:
    """Canonical models the customer named about the car in question, in order.

    A car named in a past-tense complaint is still that customer's car, so tense is not a filter
    here. A family name such as "XUV" stays weak: it can pick among verified vehicles but may
    never be emitted as a canonical model on its own.
    """
    found: dict[str, Strength] = {}
    for clause in conversation.clauses:
        if not clause.factual:
            continue
        if NOT_THE_SUBJECT_RE.search(clause.text):
            continue
        if clause.clause_negated:
            continue
        for model, strength in _models_in(clause.text, clause=clause):
            if found.get(model) is not Strength.STRONG:
                found[model] = strength
    return list(found.items())


def _dealer_models(conversation: Conversation) -> list[str]:
    models: list[str] = []
    for clause in conversation.clauses:
        if clause.authority is Authority.CUSTOMER:
            continue
        models += [m for m, _ in _models_in(clause.text) if m not in models]
    return models


def vehicle_mentions(text: str) -> list[str]:
    """Explicit vehicle references that separate requests with different subjects."""
    return [*(model for model, _ in _models_in(text)), *(norm_reg(m.group(0)) for m in REG_RE.finditer(text))]


def _models_in(text: str, *, clause: Clause | None = None) -> list[tuple[str, Strength]]:
    found: list[tuple[str, Strength]] = []
    for match in MODEL_WORD_RE.finditer(text):
        if clause is not None and clause.negated(match.start(), match.end()):
            continue
        word = match.group(0).strip()
        if model := DISTINCT_MODELS.get(word):
            found.append((model, Strength.STRONG))
        elif model := FAMILY_MODELS.get(word):
            found.append((model, Strength.WEAK))
    return found


@dataclass(frozen=True)
class IdentityResult:
    """The resolved customer and vehicle, plus whether the evidence disagreed."""

    record: dict | None
    vehicle: Vehicle
    conflict: bool = False
    ambiguous_vehicle: bool = False

    @property
    def customer_id(self) -> str | None:
        return (self.record or {}).get("customer_id")


def reconcile(records: list[dict], evidence: IdentityEvidence) -> tuple[dict | None, bool]:
    """One canonical record, or a flagged conflict when two lookups name different customers."""
    found = [record for record in records if record and record.get("customer_id")]
    if not found:
        return None, False
    ids = {record["customer_id"] for record in found}
    if len(ids) == 1:
        return found[0], False
    wanted = {r for r in evidence.written_regs}
    for record in found:  # an explicit registration outranks a shared or reused phone number
        if any(norm_reg(v["reg_number"]) in wanted for v in record.get("vehicles", [])):
            return record, True
    return None, True


def resolve_vehicle(record: dict | None, evidence: IdentityEvidence) -> tuple[Vehicle, bool]:
    """Lookup data is canonical; thread text only selects among it, or stands in when unknown."""
    vehicles = (record or {}).get("vehicles") or []
    if vehicles:
        by_reg = {norm_reg(v["reg_number"]): v for v in vehicles}
        for reg in [*reversed(evidence.written_regs), *evidence.spoken_regs]:
            if reg in by_reg:
                return _as_vehicle(by_reg[reg]), False
        preferred = [v for v in vehicles if v["model"] in evidence.preferred_models]
        if len(preferred) == 1:
            return _as_vehicle(preferred[0]), False
        matches = [v for v in vehicles if v["model"] in evidence.model_mentions]
        if len(matches) == 1:
            return _as_vehicle(matches[0]), len(evidence.model_mentions) > 1
        if not evidence.model_mentions and len(vehicles) == 1:
            return _as_vehicle(vehicles[0]), False
        return Vehicle(), True  # several credible cars and no decisive mention
    reg = evidence.written_regs[-1] if evidence.written_regs else None
    if reg is None and len(evidence.spoken_regs) == 1:
        # Nothing to verify an unknown customer against, and the plate was dictated once.
        reg = evidence.spoken_regs[0]
    strong = evidence.strong_models
    return Vehicle(model=strong[0] if strong else None, reg_number=reg), False


def _as_vehicle(record: dict) -> Vehicle:
    return Vehicle(model=record.get("model"), reg_number=norm_reg(record.get("reg_number")))


class IdentityState(StrEnum):
    """How far the lookups settled who is writing. Only a settled state may reserve inventory."""

    VERIFIED = "verified"  # one canonical customer record
    UNREGISTERED = "unregistered"  # every lookup answered, and none names an existing customer
    UNRESOLVED = "unresolved"  # conflicting records, an ambiguous name or an unanswered lookup

    @property
    def settled(self) -> bool:
        return self is not IdentityState.UNRESOLVED


# The directory caps name matches; a full page may hide further customers of the same name.
NAME_MATCH_CAP = 5


def close_name(record_name: str, name: str) -> bool:
    """Every word of the stated name is within a typo of some word of the record, in any order."""
    from difflib import SequenceMatcher

    record = fold(record_name).split()
    # 0.75 admits one wrong letter in a four-letter word ("Iyar" for "Iyer", "Kahn" for "Khan").
    return all(any(SequenceMatcher(None, w, r).ratio() >= 0.75 for r in record) for w in fold(name).split())


def whole_name_matches(matches: list[dict], name: str) -> list[dict]:
    """Records carrying the stated name as whole words; the directory itself matches substrings."""
    wanted = f" {fold(name)} "
    return [m for m in matches if wanted in f" {fold(str(m.get('name', '')))} "]


def name_candidates(matches: list[dict], name: str, evidence: IdentityEvidence) -> list[dict]:
    """Records the stated name could still belong to once the thread's own vehicles are applied.

    The directory matches substrings, so "Ram" also returns every "Ramesh"; only a whole-word
    name counts. A registration or model the thread names, which a record does not own, rules
    that record out: the claimed car belongs to somebody else or to nobody on file.
    """
    named = whole_name_matches(matches, name)
    regs = set(evidence.written_regs + evidence.spoken_regs)
    if regs:
        return [m for m in named if any(norm_reg(v["reg_number"]) in regs for v in m.get("vehicles", []))]
    models = set(evidence.model_mentions)
    if models:
        return [m for m in named if any(v["model"] in models for v in m.get("vehicles", []))]
    return named


def resolve_name(matches: list[dict], name: str, evidence: IdentityEvidence) -> tuple[dict | None, bool]:
    """(record, ambiguous): a unique corroborated record, or whether the name stays open."""
    candidates = name_candidates(matches, name, evidence)
    plates = bool(evidence.written_regs or evidence.spoken_regs)
    corroborated = plates or bool(evidence.model_mentions)
    # A full page may hide the matching customer; only a plate lookup already answered for them.
    complete = len(matches) < NAME_MATCH_CAP or plates
    if len(candidates) == 1 and corroborated and complete:
        return candidates[0], False
    return None, bool(candidates) or not complete


def vehicle_clause(conversation: Conversation, vehicle: Vehicle) -> Clause | None:
    """The clause that named this vehicle, for the cockpit's evidence trail."""
    wanted = {part for part in (vehicle.reg_number, vehicle.model) if part}
    needles = [fold(part).replace(" ", "") for part in wanted]
    for clause in reversed(conversation.customer_clauses):
        squashed = clause.text.replace(" ", "")
        if any(needle in squashed for needle in needles):
            return clause
    return None

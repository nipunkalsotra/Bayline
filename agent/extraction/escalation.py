"""Recognise live restraint failures and committed complaints to external authorities."""

import re

from agent.extraction.evidence import NEGATION_RE, Clause, Temporal

RESTRAINT_RE = re.compile(
    r"\b(?:se[ae]t[ -]?bel[dt]s?|safety belt|seat restraint|restraint system|pretensioner|"
    r"(?:belt|strap) across (?:my|the) chest)\b"
    r"|सीट[ -]?बेल्ट|सेफ्टी बेल्ट|सुरक्षा (?:बेल्ट|पट्टा)|सीट का पट्टा"
)
_RESTRAINT_PART_RE = re.compile(r"\b(?:buckle|latch|clasp)\b|बकल|बक्ल")
# Failure can itself be a negation of normal operation. Keep it inside the
# symptom span so it is distinguishable from a denial that a failure occurred.
_RESTRAINT_FAILURE_RE = re.compile(
    r"\b(?:pop\w* open|come[s]? undone|came undone|unlatch\w*|unbuckle\w*|"
    r"snap\w* open|slip\w* out|pull\w* free|"
    r"(?:won['’]?t|wouldn['’]?t|doesn['’]?t|does not|can['’]?t|cannot)\s+"
    r"(?:latch|retract|engage|lock|hold|click|stay (?:closed|fastened))|"
    r"(?:latch|lock|click|hold|pakad\w*)\s+(?:hi\s+)?(?:nahi+n?|nai)\s+"
    r"(?:hot\w*|kar\w*|lag\w*|rah\w*)|"
    r"khud\s+(?:hi\s+)?(?:khul\w*|nikal\w*)|"
    r"(?:kheench\w*|kheech\w*)\s+(?:par\s+)?(?:khul\w*|nikal\w*))\b"
    r"|खुल (?:जात|गय)|(?:खींच|खिंच).{0,22}(?:खुल|निकल)"
    r"|(?:पकड|लॉक|बंद|फंस)\S*\s+(?:ही\s+)?(?:नहीं|नही)\s+(?:रह|हो|लग|कर)"
)
_REFERENCE_RE = re.compile(r"^\s*(?:it\b|yeh?\b|woh?\b|khud\s+hi\b|यह|वह|खींच|(?:zara\s+)?khe+n?ch)")
_EXPLICIT_DENIAL_RE = re.compile(
    r"\b(?:never|did not|didn['’]?t|does not|doesn['’]?t)\b|नहीं|नही"
)
_NORMAL_RELEASE_RE = re.compile(
    r"\b(?:only when|only if|as designed)\b|\b(?:press|push)\w*\b.{0,16}\brelease\b"
    r"|(?:बटन|रिलीज).{0,12}(?:दबाने|दबाता|दबाती)"
)
_RESTRAINT_CONDITION_RE = re.compile(r"^\s*(?:if|when|agar)\b|^\s*(?:अगर|यदि|जब)")
_RESTRAINT_OBSERVED_RE = re.compile(
    r"\b(?:if|when)\s+i\s+(?:pull|tug|lean|brak)\w*\b|(?:खींचते|ब्रेक लगाते) ही"
    r"|\b(?:zara\s+)?khe+n?ch\w*\b"
)

CONSUMER_VENUE_RE = re.compile(
    r"\b(?:consumer[ -]+(?:courts?|forums?|commissions?|authorit(?:y|ies)|"
    r"(?:protection|affairs|rights|disputes?)(?:[ -]+\w+){0,3}[ -]+"
    r"(?:agency|authorit(?:y|ies)|board|bureau|commission|council|courts?|forums?|office|office[rs])))\b"
    r"|\b(?:ombudsman|up[ab]?bh?o[ck]?ta\s+(?:aayog|ayog|adalat|forum|commission))\b"
    r"|उपभोक्ता\s*(?:संरक्षण\s+)?(?:अदालत|फोरम|आयोग|प्राधिकरण|मंच)|लोकपाल"
)
_COMMITMENT_RE = re.compile(
    r"\b(?:i|we)(?:['’]ll|['’](?:m|re)\s+going to|"
    r"\s+(?:will|shall|am going to|are going to|am now|are now|intend to|plan to))"
    r"\s+(?:(?:now|formally|definitely|be)\s+)?"
    r"(?:fil(?:e|ing)|lodg(?:e|ing)|report(?:ing)?|submit(?:ting)?|tak(?:e|ing)|"
    r"escalat(?:e|ing)|contact(?:ing)?|approach(?:ing)?|rais(?:e|ing)|go(?:ing)?)\b"
    r"|\b(?:file|darj|register|case|shikayat|complaint|report)\s+(?:hi\s+)?"
    r"kar\s*(?:d[uo]+n?g[ai]|[uo]+n?g[ai]|rah[aei]\s+h(?:u|oon|un|ain))\b|\bja{1,2}[uo]+n?g[ai]\b"
    r"|(?:शिकायत|मुकदमा|दर्ज|फाइल|रिपोर्ट).{0,24}(?:कर[ूु]ँ?ग[ाी]|कर\s+द[ूु]ँ?ग[ाी])"
    r"|जा[ऊउ]ँ?ग[ाी]"
)
# A service deadline does not negate the filing decision in its consequent.
_CONSEQUENT_RE = re.compile(
    r"\b(?:then|toh?)\s+(?=(?:main|hum|i|we|up[ab]?bh?o[ck]?ta|(?:written\s+)?(?:complaint|case|shikayat))\b)"
    r"|तो\s*(?=मैं|हम|शिकायत|मुकदमा)"
)
_CONDITION_PREFIX_RE = re.compile(
    r"^\s*(?:if|unless|agar)\b|^\s*(?:अगर|यदि)|\b(?:nahi+n?|nai)\s+(?:doge|hua|kiya|aaya|mila)\b"
)
_TRAILING_CONDITION_RE = re.compile(r"\b(?:if|unless|agar)\b|अगर|यदि")
_COMPLAINT_RE = re.compile(r"\b(?:complaint|case|grievance|shikayat)\b|शिकायत|मुकदमा")
_WITHDRAWAL_RE = re.compile(
    r"\b(?:withdraw|retract|drop|take back|cancel)\b.{0,38}\b(?:complaint|grievance|case|threat)\b"
    r"|\b(?:won['’]?t|will not|no longer|not going to)\s+(?:file|lodge|submit|report|take)\b"
    r"|\b(?:complaint|shikayat)\b.{0,32}\b(?:wap[ai]s|nahi (?:kar|d[uoa]))\b"
    r"|(?:शिकायत|मुकदमा).{0,30}(?:वापस|नहीं\s+(?:कर|दर्ज))"
)
_INFORMATION_RE = re.compile(
    r"^\s*(?:how|where|when|can|could|should|may)\s+(?:do\s+)?(?:i|we)\b"
    r"|^\s*(?:should i|can you tell|please explain)\b"
)


def _nearby(previous: Clause | None, clause: Clause) -> bool:
    """Bind an omitted referent to the previous customer clause, within a short exchange."""
    if previous is None or not previous.factual:
        return False
    if previous.message_id == clause.message_id:
        return previous.index + 1 == clause.index
    return 0 < clause.position - previous.position <= 2


def restraint_fault(clause: Clause, previous: Clause | None, prior: Clause | None) -> bool:
    """Require a restraint subject and an assertion about loss of restraint."""
    if not clause.factual or _NORMAL_RELEASE_RE.search(clause.text):
        return False
    if _RESTRAINT_CONDITION_RE.search(clause.text) and not _RESTRAINT_OBSERVED_RE.search(clause.text):
        return False
    context_has_restraint = previous is not None and _nearby(previous, clause) and (
        RESTRAINT_RE.search(previous.text)
        or (
            _RESTRAINT_OBSERVED_RE.search(previous.text)
            and prior is not None
            and _nearby(prior, previous)
            and RESTRAINT_RE.search(prior.text)
        )
    )
    if not RESTRAINT_RE.search(clause.text) and not (
        context_has_restraint
        and (_RESTRAINT_PART_RE.search(clause.text) or _REFERENCE_RE.search(clause.text))
    ):
        return False
    for symptom in _RESTRAINT_FAILURE_RE.finditer(clause.text):
        if clause.historical(*symptom.span()):
            continue
        # Denials outside the symptom can negate it ("never pops open"). A
        # negative inside it ("won't lock") describes the failure itself.
        before, after = clause.text[:symptom.start()], clause.text[symptom.end():]
        if re.search(r"\b(?:never|not|no|didn['’]?t|doesn['’]?t|isn['’]?t)\b|नहीं|नही", before):
            continue
        if re.match(r"\s*(?:nahi+n?\b|नहीं|नही)", after):
            continue
        return True
    return False


def restraint_retracted(report: Clause, update: Clause) -> bool:
    """Accept an explicit denial of the same fault from the customer."""
    if not update.factual or update.temporal is not Temporal.CURRENT:
        return False
    if not RESTRAINT_RE.search(update.text) and not (
        _nearby(report, update) and _REFERENCE_RE.search(update.text)
    ):
        return False
    return any(
        _EXPLICIT_DENIAL_RE.search(update.text[:symptom.start()])
        for symptom in _RESTRAINT_FAILURE_RE.finditer(update.text)
    )


def consumer_filing(clause: Clause, previous: Clause | None) -> bool:
    """Find the customer's live commitment to approach a named consumer authority."""
    if not clause.factual:
        return False
    text = clause.text
    offset = 0
    if _CONDITION_PREFIX_RE.search(text) and (consequent := _CONSEQUENT_RE.search(text)):
        offset = consequent.end()
        text = text[offset:]
    # A condition can also follow the commitment. Its negation belongs to
    # the stated condition, outside the commitment that it qualifies.
    trailing_condition = _TRAILING_CONDITION_RE.search(text, 1)
    if trailing_condition:
        text = text[:trailing_condition.start()]
    if _INFORMATION_RE.search(text) or _WITHDRAWAL_RE.search(text):
        return False
    if not CONSUMER_VENUE_RE.search(text) and not (
        _COMPLAINT_RE.search(text) and _nearby(previous, clause) and CONSUMER_VENUE_RE.search(previous.text)
    ):
        return False
    for commitment in _COMMITMENT_RE.finditer(text):
        if NEGATION_RE.search(text[:commitment.end()]):
            continue
        if clause.historical(offset + commitment.start(), offset + commitment.end()):
            continue
        return True
    return False


def consumer_withdrawal(clause: Clause) -> bool:
    """An explicit change of mind about filing, even when the withdrawal contains a negator."""
    if not clause.factual or clause.temporal is not Temporal.CURRENT:
        return False
    match = _WITHDRAWAL_RE.search(clause.text)
    if match is None:
        return False
    # "I won't withdraw my complaint" retains the original commitment.
    return not clause.negated(0, match.start()) or match.start() == 0 or not re.search(
        r"\b(?:won['’]?t|will not|don['’]?t|not going to|never)\b|नहीं", clause.text[:match.start()]
    )

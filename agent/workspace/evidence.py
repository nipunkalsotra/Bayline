"""Map verified rule sources to exact spans in the imported conversation."""

import re
from collections import Counter
from dataclasses import dataclass

from agent.contracts import Message, Thread, Ticket
from agent.extraction import fields as rules
from agent.extraction.dates import SlotRequest
from agent.extraction.normalize import CLAUSE_SPLIT_RE, customer_messages, denukta, mask_regs, norm_text


@dataclass(frozen=True)
class Evidence:
    field: str
    message_id: str
    quote: str
    rationale: str


RAW_CLAUSES = re.compile(CLAUSE_SPLIT_RE.pattern, re.IGNORECASE)
SLOT_RATIONALE = "The customer’s own words specify the final requested slot."
ESCALATION_RATIONALES = {
    "legal_threat": "The customer mentions taking legal action.",
    "safety_risk": "The customer reports a safety concern.",
    "angry": "The customer’s language calls for manager review.",
}


def verified_evidence(thread: Thread, ticket: Ticket, slot: SlotRequest | None) -> list[Evidence]:
    turns = customer_messages(thread.messages)
    counts = Counter(message.id for message in thread.messages)
    items: list[Evidence] = []

    def add(field: str, message: Message, quote: str, rationale: str) -> None:
        item = Evidence(field, message.id, quote, rationale)
        if (
            counts[message.id] == 1
            and quote
            and quote in message.text
            and rules.scrub_injection(quote) == quote
            and item not in items
        ):
            items.append(item)

    if ticket.requested_slot and slot:
        for source in (slot.date_source, slot.window_source):
            if source is None:
                continue
            turn, clause = source
            message = turns[turn]
            original = _matching_clause(message.text, clause)
            if original:
                add("requested_slot", message, original, SLOT_RATIONALE)

    if ticket.escalation.escalate:
        reason = ticket.escalation.reason
        for message in reversed(turns):
            for sentence in rules.SENTENCE_SPLIT_RE.split(message.text):
                quote = sentence.strip()
                signals = rules.build_signals([message.model_copy(update={"text": quote})], SlotRequest())
                if rules.resolve_escalation(signals).reason == reason:
                    add("escalation", message, quote, ESCALATION_RATIONALES[reason])
            if any(item.field == "escalation" for item in items):
                break

    if ticket.sales_lead.is_lead:
        quotes = set(ticket.sales_lead.evidence)
        for message in turns:
            for sentence in rules.SENTENCE_SPLIT_RE.split(message.text):
                quote = sentence.strip()
                if quote in quotes:
                    add(
                        "sales_lead",
                        message,
                        quote,
                        "The customer expresses interest that sales can follow up on.",
                    )
            if sum(item.field == "sales_lead" for item in items) >= 3:
                break
    return items


def _matching_clause(raw: str, analysed: str) -> str | None:
    for sentence in rules.SENTENCE_SPLIT_RE.split(raw):
        if not rules.scrub_injection(sentence):
            continue
        for part in RAW_CLAUSES.split(sentence):
            if denukta(norm_text(mask_regs(part))) == analysed:
                return part.strip()
    return None

"""Project the agent's own verified evidence into the shape the cockpit renders."""

from dataclasses import dataclass

from agent.extraction.evidence import Evidence as RuleEvidence

# The cockpit renders a card per field; anything else stays in the internal trace.
COCKPIT_FIELDS = ("requested_slot", "escalation", "sales_lead")
MAX_PER_FIELD = 3


@dataclass(frozen=True)
class Evidence:
    """One quote the advisor can jump to, with offsets a browser can use directly."""

    field: str
    message_id: str
    quote: str
    rationale: str
    start: int
    end: int


def verified_evidence(items: tuple[RuleEvidence, ...]) -> list[Evidence]:
    """Keep the cockpit's fields, in thread order, capped per field. Quotes are already verbatim."""
    counts: dict[str, int] = {}
    projected: list[Evidence] = []
    for item in sorted(items, key=lambda e: (e.clause.position, e.clause.index)):
        if item.field not in COCKPIT_FIELDS or not item.quote:
            continue
        if counts.get(item.field, 0) >= MAX_PER_FIELD:
            continue
        counts[item.field] = counts.get(item.field, 0) + 1
        projected.append(
            Evidence(
                field=item.field,
                message_id=item.clause.message_id,
                quote=item.quote,
                rationale=item.reason,
                start=item.utf16_start,
                end=item.utf16_end,
            )
        )
    return projected

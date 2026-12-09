"""Identity and vehicle resolution from thread text plus verified lookup records."""

import re
from dataclasses import dataclass, field

from agent.contracts import Message, Vehicle
from agent.extraction.normalize import (
    clauses,
    customer_messages,
    denukta,
    norm_phone,
    norm_reg,
    norm_text,
    spoken_regs,
    written_regs,
)

# Canonical dealership models; the value is the exact name the lookup records use.
# fmt: off
MODEL_ALIASES: dict[str, str] = {
    "city": "Honda City", "सिटी": "Honda City",
    "creta": "Hyundai Creta", "क्रेटा": "Hyundai Creta",
    "venue": "Hyundai Venue", "वेन्यू": "Hyundai Venue",
    "verna": "Hyundai Verna", "वरना": "Hyundai Verna", "वर्ना": "Hyundai Verna",
    "i20": "Hyundai i20", "आई20": "Hyundai i20", "आइ20": "Hyundai i20",
    "seltos": "Kia Seltos", "सेल्टोस": "Kia Seltos",
    "sonet": "Kia Sonet", "सोनेट": "Kia Sonet",
    "hector": "MG Hector", "हेक्टर": "MG Hector",
    "scorpio": "Mahindra Scorpio-N", "scorpion": "Mahindra Scorpio-N", "स्कॉर्पियो": "Mahindra Scorpio-N",
    "xuv700": "Mahindra XUV700", "xuv": "Mahindra XUV700", "एक्सयूवी": "Mahindra XUV700",
    "baleno": "Maruti Baleno", "बलेनो": "Maruti Baleno",
    "brezza": "Maruti Brezza", "ब्रेज़ा": "Maruti Brezza", "ब्रेजा": "Maruti Brezza",
    "dzire": "Maruti Dzire", "desire": "Maruti Dzire", "डिज़ायर": "Maruti Dzire", "डिजायर": "Maruti Dzire",
    "swift": "Maruti Swift", "स्विफ्ट": "Maruti Swift",
    "nexon": "Tata Nexon", "नेक्सन": "Tata Nexon", "नेक्सॉन": "Tata Nexon",
    "punch": "Tata Punch", "पंच": "Tata Punch",
    "glanza": "Toyota Glanza", "ग्लैंज़ा": "Toyota Glanza", "ग्लैंजा": "Toyota Glanza",
    "innova": "Toyota Innova Crysta", "crysta": "Toyota Innova Crysta", "इनोवा": "Toyota Innova Crysta",
}
# fmt: on
MODEL_ALIASES = {denukta(k): v for k, v in MODEL_ALIASES.items()}

# A model named inside one of these clauses is not the car being serviced.
NOT_THE_SUBJECT_RE = re.compile(
    r"\btheek hai\b|\bthik hai\b|\bis fine\b|\bok hai\b|\bnahi\b|नहीं|ठीक है"
    r"|\bon-?road\b|\bkitna padega\b|\bnaya\b|\bnayi\b|नया|नयी|\bnew\b|\btest drive\b|\bscheme\b"
    r"|\bexchange\b|\bquote\b|\bliya hai\b|\blunga\b|\blungi\b|\bsochna\b|\bbhai ne\b|\bshowroom\b"
    r"|\bamt\b|\bprice\b|\brate\b|\boptions\b"
)
NAME_RE = re.compile(
    r"\b([A-Z][a-z]{2,15})\s+here\b|\bthis is ([A-Z][a-z]{2,15})\b|\bmain ([A-Z][a-z]{2,15}) bol\b"
    r"|\b([A-Z][a-z]{2,15}) bol rah[ia]\b"
)


@dataclass
class IdentityEvidence:
    """Everything the thread itself claims about who is writing and about which car."""

    phones: list[str] = field(default_factory=list)
    written_regs: list[str] = field(default_factory=list)
    spoken_regs: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    model_mentions: list[str] = field(default_factory=list)


def collect_evidence(messages: list[Message]) -> IdentityEvidence:
    customer_turns = customer_messages(messages)
    phones: list[str] = []
    for message in reversed(customer_turns):  # most recent number first
        phone = norm_phone(message.phone)
        if phone not in phones:
            phones.append(phone)
    written: list[str] = []
    spoken: list[str] = []
    names: list[str] = []
    for message in customer_turns:
        written += [r for r in written_regs(message.text) if r not in written]
        spoken += [r for r in spoken_regs(message.text) if r not in spoken and r not in written]
        names += [g for m in NAME_RE.finditer(message.text) for g in m.groups() if g]
    return IdentityEvidence(
        phones=phones,
        written_regs=written,
        spoken_regs=spoken,
        names=names,
        model_mentions=model_mentions(customer_turns),
    )


def model_mentions(customer_turns: list[Message]) -> list[str]:
    """Canonical models the customer named about the car in question, in order."""
    found: list[str] = []
    for message in customer_turns:
        for clause in clauses(denukta(norm_text(message.text))):
            if NOT_THE_SUBJECT_RE.search(clause):
                continue
            for word in re.findall(r"[ऀ-ॿ]+|[a-z0-9]+", clause):
                model = MODEL_ALIASES.get(word)
                if model and model not in found:
                    found.append(model)
    return found


def resolve_vehicle(record: dict | None, evidence: IdentityEvidence) -> Vehicle:
    """Lookup data is canonical; thread text only selects among it, or stands in when unknown."""
    vehicles = (record or {}).get("vehicles") or []
    if vehicles:
        by_reg = {norm_reg(v["reg_number"]): v for v in vehicles}
        for reg in evidence.written_regs + evidence.spoken_regs:
            if reg in by_reg:
                return _as_vehicle(by_reg[reg])
        named = [v for v in vehicles if v["model"] in evidence.model_mentions]
        if len({v["reg_number"] for v in named}) == 1:
            return _as_vehicle(named[0])
        if not named and len(vehicles) == 1:
            return _as_vehicle(vehicles[0])
        return Vehicle()  # several credible cars and no decisive mention
    reg = evidence.written_regs[0] if evidence.written_regs else None
    model = evidence.model_mentions[0] if evidence.model_mentions else None
    return Vehicle(model=model, reg_number=reg)


def _as_vehicle(record: dict) -> Vehicle:
    return Vehicle(model=record.get("model"), reg_number=norm_reg(record.get("reg_number")))

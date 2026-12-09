"""Typed mirrors of the supplied thread and ticket schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Channel = Literal["whatsapp", "sms"]
Sender = Literal["customer", "dealer"]
MessageType = Literal["text", "voice_note_transcript", "forwarded"]
Intent = Literal[
    "service_booking",
    "reschedule",
    "cancel",
    "pickup_drop",
    "complaint",
    "insurance_renewal",
    "payment_query",
    "status_query",
    "other",
]
IssueCategory = Literal[
    "periodic_service",
    "brakes",
    "ac",
    "engine",
    "electrical",
    "battery",
    "tyres",
    "body_paint",
    "noise_vibration",
    "other",
    "none",
]
Urgency = Literal["low", "medium", "high"]
Mood = Literal["positive", "neutral", "frustrated", "angry"]
Window = Literal["morning", "afternoon", "evening"]
BookingStatus = Literal["booked", "awaiting_customer", "not_needed"]
EscalationReason = Literal["angry", "legal_threat", "safety_risk", "none"]
LeadInterest = Literal["new_car", "exchange", "accessories", "extended_warranty", "none"]


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    channel: Channel
    sender: Sender
    phone: str
    ts: datetime
    type: MessageType
    text: str


class Thread(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread_id: str
    dealership: str
    now: datetime
    messages: list[Message] = Field(min_length=1)


class Vehicle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str | None = None
    reg_number: str | None = None


class Slot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    window: Window


class Booking(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: BookingStatus
    slot_id: str | None = None
    ticket_id: str | None = None


class Escalation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    escalate: bool = False
    reason: EscalationReason = "none"


class SalesLead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_lead: bool = False
    interest: LeadInterest = "none"
    evidence: list[str] = Field(default_factory=list)


class Usage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


class Ticket(BaseModel):
    """Exactly the grader response: no extra keys, nulls preserved."""

    model_config = ConfigDict(extra="forbid")

    thread_id: str
    customer_id: str | None = None
    intent: Intent
    vehicle: Vehicle
    issue_category: IssueCategory
    urgency: Urgency
    mood: Mood
    requested_slot: Slot | None = None
    booking: Booking
    escalation: Escalation
    sales_lead: SalesLead
    injection_detected: bool = False
    needs_human: bool = False
    usage: Usage

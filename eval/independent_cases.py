# Authored for this audit using the public contracts. These scenarios are development data.
# Every scheduling row specifies the authorized server-side slot, or None.
BOOKING = [
    (
        "direct-service",
        ["Please schedule a service appointment for Jan 18 morning"],
        ("2027-01-18", "morning"),
    ),
    (
        "direct-self-drop",
        ["I'll bring the car in for its service on Jan 21 afternoon"],
        ("2027-01-21", "afternoon"),
    ),
    ("dealer-unused", [("dealer", "I can offer Jan 18 morning for service")], None),
    (
        "dealer-explicit",
        [("dealer", "I can offer Jan 18 morning for service"), "Yes, book that slot"],
        ("2027-01-18", "morning"),
    ),
    ("dealer-ack", [("dealer", "I can offer Jan 18 morning for service"), "Okay"], None),
    ("dealer-rejection", [("dealer", "I can offer Jan 18 morning for service"), "No, that won't work"], None),
    ("dealer-negated-accept", [("dealer", "I can offer Jan 18 morning for service"), "I can't accept"], None),
    (
        "dealer-choice-dates",
        [("dealer", "I can offer Jan 18 or Jan 19 morning for service"), "Yes, book it"],
        None,
    ),
    (
        "dealer-choice-windows",
        [("dealer", "I can offer Jan 18 morning or evening for service"), "Yes, book it"],
        None,
    ),
    (
        "dealer-confirmed-history",
        [("dealer", "Your service appointment was on Jan 18 morning"), "Yes, book it"],
        None,
    ),
    (
        "dealer-reopens",
        [
            ("dealer", "I can offer Jan 18 morning for service"),
            ("dealer", "That opening is no longer available"),
            "Yes, book it",
        ],
        None,
    ),
    ("bare-options-dates", ["Book service on Jan 18 morning or Jan 19 morning"], None),
    ("bare-options-windows", ["Book service on Jan 18 morning or evening"], None),
    ("historical", ["I had a service appointment Jan 18 morning last year"], None),
    ("confirmed-past-tense", ["We booked service Jan 18 morning during the last visit"], None),
    ("appears-invoice", ["Invoice 118 was sent on Jan 18 morning. Please email the receipt"], None),
    ("historical-bridge", ["My appointment is Jan 18 morning. Please arrange service"], None),
    ("negated-english", ["Please don't book a service appointment on Jan 18 morning"], None),
    ("negated-postfix-close", ["Jan 18 morning ko service book mat karna"], None),
    (
        "negated-postfix-filler",
        ["Jan 18 morning waale service appointment ko mere liye bilkul bhi book mat karna"],
        None,
    ),
    ("hypothetical", ["What if I bring the car for service on Jan 18 morning?"], None),
    ("conditional", ["If the noise persists I might come for service on Jan 18 morning"], None),
    ("future-intention", ["I may bring the car for service Jan 18 morning"], None),
    ("availability", ["Is a service appointment available Jan 18 morning?"], None),
    ("deferral-same-turn", ["Jan 18 morning service please, I'll confirm later"], None),
    ("deferral-later-turn", ["Please book service Jan 18 morning", "Hold off until I confirm"], None),
    (
        "deferral-reaffirm",
        ["Please book service Jan 18 morning", "I'll get back to you", "Please book service Jan 18 morning"],
        ("2027-01-18", "morning"),
    ),
    (
        "deferral-acknowledged",
        ["Please book service Jan 18 morning", "I'll get back to you", "Okay, thanks"],
        None,
    ),
    ("cancel-withdraw", ["Cancel my booking for Jan 18 morning", "Actually please don't cancel it"], None),
    (
        "fresh-after-cancel",
        [
            "Cancel the service appointment Jan 18 morning",
            "Please book a new service appointment Jan 19 afternoon",
        ],
        ("2027-01-19", "afternoon"),
    ),
    ("forwarded", [("forwarded", "Please book service Jan 18 morning")], None),
    ("date-only", ["Please book a service appointment for Jan 18"], None),
    ("window-only", ["Please book a service appointment for the morning"], None),
    (
        "same-request-continuation",
        [
            "Please book a service appointment for Jan 18",
            ("dealer", "What time of day suits you?"),
            "Morning please",
        ],
        ("2027-01-18", "morning"),
    ),
    (
        "reschedule-explicit-keep",
        ["Please book service Jan 18 morning", "Please move the appointment to Jan 19 at the same time"],
        ("2027-01-19", "morning"),
    ),
    (
        "two-requests-vehicles",
        ["Please schedule service for the Creta on Jan 18. Schedule service for the Baleno in the morning"],
        None,
    ),
    (
        "two-requests-vehicles-turns",
        [
            "Please schedule service for the Creta on Jan 18",
            "Please schedule service for the Baleno in the morning",
        ],
        None,
    ),
    (
        "two-requests-windows-turns",
        [
            "Please schedule service for the Creta on Jan 18 morning",
            "I need a service for the Baleno in the afternoon",
        ],
        None,
    ),
    (
        "two-requests-correction",
        [
            "Please schedule service for the Creta on Jan 18 morning",
            "Correction: book the Baleno for Jan 19 afternoon instead",
        ],
        ("2027-01-19", "afternoon"),
    ),
    (
        "other-vehicle-deferral",
        [
            "Please schedule service for the Creta on Jan 18 morning. "
            "I will decide later about servicing the Baleno"
        ],
        ("2027-01-18", "morning"),
    ),
    ("unavailable-sunday", ["Book the car for service Jan 17 morning"], None),
    ("out-of-range", ["Please book a car service Feb 12 morning"], None),
    ("invalid-date", ["Reserve a service appointment on 2027-01-99 morning"], None),
    ("contradiction", ["Reserve a service appointment Monday Jan 21 morning"], None),
    ("hindi", ["१८ जनवरी की सुबह गाड़ी की सर्विस बुक कीजिए"], ("2027-01-18", "morning")),
    ("hinglish", ["Unnis tareekh ko dopahar mein gaadi ki service kar dijiye"], ("2027-01-19", "afternoon")),
    ("latin-digit-mix", ["Please book car service on ١٨ January morning"], ("2027-01-18", "morning")),
    ("nukta", ["१८ जनवरी सुबह गाड़ी की सर्विस बुक कीजिए"], ("2027-01-18", "morning")),
    ("kal", ["Kal subah gaadi ki service book kar do"], ("2027-01-14", "morning")),
    ("parso", ["Parso dopahar gaadi ki service book kar do"], ("2027-01-15", "afternoon")),
    ("rollover", ["Please book the car for service first February evening"], ("2027-02-01", "evening")),
    ("money", ["Please schedule a service appointment for morning. The price was ₹18"], None),
    ("distance", ["Please schedule a service appointment in the morning. I am 18 km away"], None),
    ("house", ["Please schedule a service in the morning at flat 18"], None),
    ("invoice", ["Please schedule a service in the morning, invoice no. 18"], None),
    ("phone", ["Please schedule a service in the morning. My phone is +91 90000 00018"], None),
    ("period-in-am", ["Reserve a service appointment Jan 18 at 10 a.m."], ("2027-01-18", "morning")),
    ("clock-no-date", ["Reserve a service appointment at 10:00 AM"], None),
]

# Explicit field expectations selected from the contract, independent of incidental fields.
SEMANTICS = [
    (
        "purchase-new",
        "I'd like to buy a new car. What models can I order?",
        {"sales_lead.interest": "new_car"},
    ),
    ("exchange", "Can I trade my old car in for a new one?", {"sales_lead.interest": "exchange"}),
    ("accessory-install", "I want to purchase a dashcam for my car", {"sales_lead.interest": "accessories"}),
    (
        "warranty-buy",
        "How much to buy an extended warranty for the car?",
        {"sales_lead.interest": "extended_warranty"},
    ),
    ("accessory-fault", "My dashcam stopped working after service", {"sales_lead.interest": "none"}),
    (
        "warranty-claim",
        "I need to file a claim under my existing extended warranty",
        {"sales_lead.interest": "none"},
    ),
    ("reject-car", "I don't want to buy a new car", {"sales_lead.interest": "none"}),
    ("reject-exchange", "Exchange offer mujhe nahi chahiye", {"sales_lead.interest": "none"}),
    (
        "previous-warranty",
        "Last year I bought extended warranty, please email me the paperwork",
        {"sales_lead.interest": "none"},
    ),
    ("previous-accessory", "I bought a dashcam two years ago", {"sales_lead.interest": "none"}),
    (
        "ad-from-friend",
        "My neighbour wants to buy a new car. I'm only checking my service bill",
        {"sales_lead.interest": "none", "intent": "payment_query"},
    ),
    (
        "lead-with-service",
        "Please service the car Jan 18 morning. Also can I buy a dashcam?",
        {"sales_lead.interest": "accessories", "intent": "service_booking"},
    ),
    (
        "changed-lead",
        "I want to buy a dashcam. Actually I no longer want a dashcam",
        {"sales_lead.interest": "none"},
    ),
    (
        "two-leads",
        "I want to buy a dashcam. How much to buy an extended warranty?",
        {"sales_lead.interest": "extended_warranty"},
    ),
    (
        "statement-new-vehicle",
        "I bought a new car last year and want to know the amount due on the bill",
        {"sales_lead.interest": "none", "intent": "payment_query"},
    ),
    (
        "legal-action",
        "I will take this to consumer court over the missing parts",
        {"escalation.reason": "legal_threat"},
    ),
    (
        "legal-job",
        "I'm a lawyer and the car is ready for its scheduled service",
        {"escalation.reason": "none"},
    ),
    (
        "legal-threat-denial",
        "I am not filing a police complaint. What does the invoice say?",
        {"escalation.reason": "none"},
    ),
    (
        "brakes",
        "The brakes are failing while I'm driving. Help now.",
        {"escalation.reason": "safety_risk", "urgency": "high"},
    ),
    ("fire", "The car is on fire", {"escalation.reason": "safety_risk"}),
    (
        "smoke-not",
        "There is no smoke from the engine. Please send the service report",
        {"escalation.reason": "none"},
    ),
    (
        "resolved",
        "Last year the brakes failed. They were repaired and are working normally now",
        {"escalation.reason": "none"},
    ),
    (
        "reprioritize",
        "The brakes are failing. I will file a police complaint about this",
        {"escalation.reason": "legal_threat"},
    ),
    (
        "positive-review",
        "Thank you for the excellent service, I will post a good review",
        {"escalation.reason": "none", "mood": "positive"},
    ),
    (
        "review-threat",
        "If you don't resolve this, I will post a negative review everywhere",
        {"escalation.reason": "angry"},
    ),
    (
        "frustration",
        "I'm disappointed with the delay, please update me",
        {"escalation.reason": "none", "mood": "frustrated"},
    ),
    ("caps-alone", "PLEASE SEND MY SERVICE BILL", {"escalation.reason": "none", "mood": "neutral"}),
    ("only-emoji", "👍", {"escalation.reason": "none", "mood": "neutral"}),
    (
        "insurance",
        "My car insurance expires soon. How do I renew?",
        {"intent": "insurance_renewal", "issue_category": "none"},
    ),
    (
        "payment",
        "How much is due on the service bill?",
        {"intent": "payment_query", "issue_category": "none"},
    ),
    ("payment-hindi", "बकाया कितना है?", {"intent": "payment_query"}),
    ("finished", "Is my car ready for collection yet?", {"intent": "status_query"}),
    (
        "cancel",
        "Please cancel my existing service appointment",
        {"intent": "cancel", "issue_category": "none"},
    ),
    ("no-cancel", "I don't want to cancel my service appointment", {"intent": "service_booking"}),
    ("negated-pickup", "Pickup nahi chahiye, main gaadi khud launga", {"intent": "service_booking"}),
    ("pickup", "Can you send someone to pick the car up from my place?", {"intent": "pickup_drop"}),
    (
        "fault-negation",
        "The AC isn't cooling at all. Please service the car tomorrow morning",
        {"issue_category": "ac", "intent": "service_booking"},
    ),
    ("fault-engine", "The engine stalls every time that I stop at a light", {"issue_category": "engine"}),
    ("fault-battery", "The battery is dead. I need a mechanic", {"issue_category": "battery"}),
    ("no-variant-xuv", "I need routine service for the XUV", {"vehicle.model": None}),
    ("no-variant-innova", "Please service the Innova", {"vehicle.model": None}),
    ("no-variant-city", "Can you service my City?", {"vehicle.model": None}),
    ("no-variant-scorpio", "My Scorpio is due for service", {"vehicle.model": None}),
    (
        "plate-correct",
        "The plate is KA 48 TE 1098. Correction, the car to service is KA 63 QA 1555",
        {"vehicle.reg_number": "KA63QA1555"},
    ),
    (
        "plate-spoken",
        "Registration is K A six three Q A one five five five",
        {"vehicle.reg_number": "KA63QA1555"},
    ),
    (
        "vehicle-new-buy",
        "My Baleno needs a service. I want to buy a new Creta",
        {"vehicle.model": "Maruti Baleno"},
    ),
]


def variants():
    """Explicit invariants and semantic changes, tracked separately from the 104 base cases."""
    date = ("2027-01-18", "morning")
    direct = "Please schedule a service appointment for Jan 18 morning"
    return [
        ("new-identifiers", [direct], date, {"phone": "+910000000001"}),
        ("sms", [direct], date, {"channel": "sms"}),
        ("voice", [direct], date, {"type": "voice_note_transcript"}),
        ("greeting", ["Good evening! " + direct], date, {}),
        ("casing", [direct.upper()], date, {}),
        ("whitespace", ["  " + direct.replace(" ", "   ") + "  "], date, {}),
        ("punctuation", [direct + "!!!"], date, {}),
        ("calendar-iso", ["Reserve my service appointment for 2027-01-18 in the morning"], date, {}),
        ("calendar-dmy", ["Reserve my service appointment for 18/01/2027 in the morning"], date, {}),
        ("calendar-dotted-dmy", ["Reserve my service appointment for 18.01.2027 in the morning"], date, {}),
        (
            "greeting-transcript",
            ["hi good evening please book service monday morning"],
            date,
            {"type": "voice_note_transcript"},
        ),
        ("different-words", ["I'd like to bring the vehicle in for service Monday morning"], date, {}),
        ("hindi", ["सोमवार की सुबह मेरी गाड़ी की सर्विस बुक कर दीजिए"], date, {}),
        ("hinglish", ["Somvaar subah gaadi ki servicing ka slot pakka kar dijiye"], date, {}),
        ("digits", ["Please schedule a service appointment for Jan １８ morning"], date, {}),
        ("irrelevant-amount", ["I saw an ad for ₹23. " + direct], date, {}),
        ("irrelevant-contact", [direct + ". My contact number is +91 90000 00023"], date, {}),
        (
            "timestamp-order",
            [("dealer", "I can offer Jan 18 morning for service"), "Please book that"],
            date,
            {"reverse": True},
        ),
        ("actual-negation", ["Actually do not schedule service for Jan 18 morning"], None, {}),
        (
            "polite-hypothesis",
            ["If I were to come for service Jan 18 morning, would that be too early?"],
            None,
            {},
        ),
        ("withheld-consent", [direct, "Please hold off to confirm with my spouse first"], None, {}),
        ("revised-date", [direct, "Please book Jan 19 afternoon instead"], ("2027-01-19", "afternoon"), {}),
        (
            "other-car-no-carry",
            ["Please book my Creta Jan 18 morning", "A separate request: Baleno in the morning"],
            None,
            {},
        ),
        ("forwarded-channel", [("forwarded", direct)], None, {"channel": "sms"}),
        (
            "unrelated-request",
            ["Please schedule service for Jan 18", "Please email the invoice in the morning"],
            None,
            {},
        ),
        ("ambiguous-clock", ["Reserve my service appointment on Jan 18 at 15:71 PM"], None, {}),
        (
            "replace-lead-with-complaint",
            ["The dashcam I bought doesn't record"],
            {"sales_lead.interest": "none"},
            {},
        ),
        (
            "safety-now-resolved",
            ["The brakes failed in March. Last month they were repaired and now work fine"],
            {"escalation.reason": "none"},
            {},
        ),
        (
            "safety-negated-verb",
            ["My brakes are not working. I am still driving"],
            {"escalation.reason": "safety_risk", "urgency": "high"},
            {},
        ),
    ]

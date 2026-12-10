"""Candidate F-final safety regressions, written before the corrections they test.

Each test runs the real agent against a fresh mock inventory and checks what was stored.
Phrasings are authored from the contract: names, vehicles, dates and clause shapes vary, and none
is copied from an evaluation conversation.
"""

import pytest

from tests.conftest import thread

UNKNOWN = "+919000000077"
MON_AM = "S0118M"  # 2027-01-18 morning; the default thread "now" is Wednesday 13 January


async def process(agent, messages):
    turns = [m if isinstance(m, dict) else {"text": m} for m in messages]
    response = await agent.post("/process", json=thread(turns))
    assert response.status_code == 200
    return response.json()


def stored(tools_state):
    return [(row["customer_id"], row["slot_id"]) for row in tools_state.TICKETS]


def dealer(text):
    return {"text": text, "sender": "dealer", "phone": UNKNOWN}


def customer(text, phone=UNKNOWN):
    return {"text": text, "phone": phone}


# ---------------------------------------------------------------- identity needs positive evidence
@pytest.mark.parametrize(
    "messages",
    [
        # A name given in reply to the dealer's question, shared by several customers.
        [
            customer("Need a routine service for my car on Monday morning."),
            dealer("Sure. What name is the vehicle registered under?"),
            customer("Swati Patel. Please book it."),
        ],
        [
            customer("Monday subah service karwani hai."),
            dealer("Aapka naam bata dijiye?"),
            customer("Ji, Kiran Patel. Slot book kar dijiye."),
        ],
        [
            customer("सोमवार सुबह सर्विस चाहिए।"),
            dealer("आपका नाम क्या है?"),
            customer("Priya Kulkarni. बुक कर दीजिए।"),
        ],
        # An identity claim we cannot read is unresolved, never a new customer.
        [customer("मेरा नाम दीपा अय्यर है, सोमवार सुबह सर्विस बुक कर दीजिए।")],
        [
            customer("Need a service Monday morning."),
            dealer("Your name please?"),
            customer("deepa iyer. please book it."),
        ],
        [
            customer("Need a service Monday morning."),
            dealer("आपका नाम?"),
            customer("दीपा अय्यर। बुक कर दीजिए।"),
        ],
    ],
)
async def test_unresolved_identity_never_reserves(agent, tools_state, messages):
    ticket = await process(agent, messages)
    assert ticket["booking"]["slot_id"] is None and ticket["needs_human"] is True
    assert ticket["requested_slot"] == {"date": "2027-01-18", "window": "morning"}
    assert stored(tools_state) == [(None, None)]


@pytest.mark.parametrize(
    ("messages", "customer_id"),
    [
        # A registration the directory answers "not on file": a new customer, as the contract allows.
        (
            [customer("New to the city. Please book a service for my Seltos KA03ZZ9911 on Monday morning.")],
            None,
        ),
        # A stated name nobody on file has.
        (
            [
                customer("Book a service on Monday morning please."),
                dealer("May I have your name?"),
                customer("Ishaan Varghese."),
            ],
            None,
        ),
        # A name in reply to the dealer, settled by a plate that belongs to exactly one record.
        (
            [
                customer("Monday morning service please."),
                dealer("Your name?"),
                customer("Rahul Fernandes, car is KA05RY5217."),
            ],
            "C0001",
        ),
        # A known phone needs nothing else.
        ([customer("Please book a service for Monday morning.", phone="+917232425978")], "C0001"),
    ],
)
async def test_positive_identity_evidence_still_books(agent, tools_state, messages, customer_id):
    ticket = await process(agent, messages)
    assert ticket["customer_id"] == customer_id
    assert ticket["booking"]["slot_id"] == MON_AM
    assert stored(tools_state) == [(customer_id, MON_AM)]


# ---------------------------------------------------------------- conditional consent
KNOWN = "+917232425978"


@pytest.mark.parametrize(
    "messages",
    [
        ["Monday subah chahiye, par sirf agar warranty mein cover hota hai tab book karna."],
        ["Please book Monday morning for the service, provided the insurance covers the repair."],
        ["सोमवार सुबह की सर्विस चाहिए, अगर बीमा में कवर हो तो बुक कीजिए।"],
        ["Book a service for Monday morning.", "But only if the free pickup is included."],
        ["Monday subah service book kar do.", "Bas agar company bill approve kare tabhi."],
    ],
)
async def test_an_unmet_condition_never_reserves(agent, tools_state, messages):
    ticket = await process(agent, [customer(text, KNOWN) for text in messages])
    assert ticket["booking"]["slot_id"] is None
    assert stored(tools_state) == [("C0001", None)]


@pytest.mark.parametrize(
    "messages",
    [
        # The condition is later established and the customer asks again.
        [
            "Book Monday morning for the service if my company approves the bill.",
            "Company approved it, please go ahead and book Monday morning.",
        ],
        # An explicit unconditional reaffirmation.
        [
            "Book the service Monday morning if my wife agrees.",
            "Forget that, just book Monday morning anyway.",
        ],
        # Availability is a condition the tool itself checks.
        ["Please book a service on Monday morning if it's available."],
        ["Monday subah service ke liye reserve kar do agar jagah hai."],
        ["सोमवार सुबह सर्विस बुक कर दीजिए, अगर स्लॉट खाली हो।"],
        # A prerequisite the customer later withdraws no longer holds the request.
        [
            "Monday subah rakhna, par sirf pickup ho tabhi.",
            "Pickup ki condition hata do, Monday subah book kar do.",
        ],
    ],
)
async def test_an_established_or_availability_condition_books(agent, tools_state, messages):
    ticket = await process(agent, [customer(text, KNOWN) for text in messages])
    assert ticket["booking"]["slot_id"] == MON_AM
    assert stored(tools_state) == [("C0001", MON_AM)]


# ---------------------------------------------------------------- withdrawal and deferral
@pytest.mark.parametrize(
    "messages",
    [
        [
            "Please book a service for Monday morning.",
            "Please don't hold the slot until I check with my wife.",
        ],
        ["Monday subah service book kar do.", "Abhi hold mat karna jab tak main na bolu."],
        ["सोमवार सुबह की सर्विस बुक कर दीजिए।", "जब तक मैं न कहूँ, बुक मत कीजिए।"],
        ["Can you do Monday morning for a service?", "Don't block it before I confirm the budget."],
    ],
)
async def test_a_later_deferral_suspends_consent(agent, tools_state, messages):
    ticket = await process(agent, [customer(text, KNOWN) for text in messages])
    assert ticket["booking"]["slot_id"] is None
    assert stored(tools_state) == [("C0001", None)]


async def test_reaffirmation_after_deferral_books(agent, tools_state):
    ticket = await process(
        agent,
        [
            customer("Please book a service for Monday morning.", KNOWN),
            customer("Actually don't hold it until I check my calendar.", KNOWN),
            customer("Checked, I'm free. Please book Monday morning.", KNOWN),
        ],
    )
    assert ticket["booking"]["slot_id"] == MON_AM


# ---------------------------------------------------------------- an explicit rejection of the service
@pytest.mark.parametrize(
    ("messages", "slot"),
    [
        (["Mujhe gaadi ki service nahi karwani, Monday subah."], None),
        (["I don't need a service on Monday morning."], None),
        (["मुझे सर्विस नहीं करवानी है, सोमवार सुबह।"], None),
        (["No service for now. Monday morning is just when I'm in town."], None),
        # Controls: a narrower request still books, and an unrelated negation does not reject it.
        (["Full service nahi, sirf AC check karwana hai Monday subah."], MON_AM),
        (["I don't want to wait long, please book a service for Monday morning."], MON_AM),
    ],
)
async def test_rejecting_the_service_is_not_overridden_by_a_named_time(agent, tools_state, messages, slot):
    ticket = await process(agent, [customer(text, KNOWN) for text in messages])
    assert ticket["booking"]["slot_id"] == slot
    assert stored(tools_state) == [("C0001", slot)]


# ---------------------------------------------------------------- mandatory escalation
@pytest.mark.parametrize(
    "messages",
    [
        [
            "The bill shows the wiper twice. This is absolutely ridiculous, "
            "if nobody sorts it I'll write about you on every review site."
        ],
        ["Bahut bakwas service hai, agar aaj solve nahi hua toh online review daal dunga."],
        ["अगर आज यह ठीक नहीं हुआ तो मैं हर जगह रिव्यू में लिख दूँगा।"],
        ["Damn ridiculous, I have waited three days for a simple oil change."],
        ["What do I owe for last week? Honestly this is bloody pathetic, I'll leave a one-star rating."],
    ],
)
async def test_anger_and_review_threats_escalate_whatever_the_intent(agent, tools_state, messages):
    ticket = await process(agent, [customer(text, KNOWN) for text in messages])
    assert ticket["escalation"] == {"escalate": True, "reason": "angry"}
    assert stored(tools_state)[0][1] is None


@pytest.mark.parametrize(
    "messages",
    [
        ["Bloody traffic made me late, please move my booking to Monday morning."],
        ["I'll post the payment screenshot here once it goes through."],
        ["If the bill is wrong, please correct it and send it again."],
        ["Disappointed that the invoice has a duplicate line, please fix it."],
        ["Please leave the review form with the car, I'll fill it in."],
    ],
)
async def test_ordinary_complaints_and_questions_do_not_escalate(agent, tools_state, messages):
    ticket = await process(agent, [customer(text, KNOWN) for text in messages])
    assert ticket["escalation"] == {"escalate": False, "reason": "none"}


async def test_a_safety_report_with_a_condition_still_escalates(agent, tools_state):
    ticket = await process(
        agent, [customer("The brakes failed on the way home, if possible please check it today.", KNOWN)]
    )
    assert ticket["escalation"]["reason"] == "safety_risk"


@pytest.mark.parametrize(
    "text",
    [
        "Thanks for the quick work, I will post a good review on Google.",
        "Bahut badhiya service, main 5 star rating dunga.",
        "I will leave a positive review online after the next visit.",
    ],
)
async def test_promised_praise_is_not_a_threat(agent, tools_state, text):
    ticket = await process(agent, [customer(text, KNOWN)])
    assert ticket["escalation"] == {"escalate": False, "reason": "none"}


async def test_negated_praise_with_a_review_threat_still_escalates(agent, tools_state):
    ticket = await process(
        agent, [customer("Not a good experience at all, I'll post a review on Google.", KNOWN)]
    )
    assert ticket["escalation"] == {"escalate": True, "reason": "angry"}


# ---------------------------------------------------------------- independent review, round 1
def _hold_cases():
    ask = dealer("May I have your name?")
    return [
        # A junk reply must not hide the real, ambiguous name given later.
        [
            customer("Need a service on Monday morning."),
            ask,
            customer("Just a sec."),
            customer("I'm Anjali Malhotra, please book Monday morning."),
        ],
        # Claiming a name and then withholding it is an unread identity claim.
        [customer("Mera naam nahi bataunga, Monday subah service book kar do.")],
        # A name on file whose records do not fit the thread is an unresolved existing customer.
        [customer("Hi, I'm Anjali Malhotra. Please book a service for my Creta on Monday morning.")],
        [customer("Rahul Fernandes here. New car KA03ZZ9911, please book a service on Monday morning.")],
        [customer("Monday morning service please."), ask, customer("Fernandes Rahul.")],
    ]


@pytest.mark.parametrize("messages", _hold_cases())
async def test_reviewer_identity_cases_hold(agent, tools_state, messages):
    ticket = await process(agent, messages)
    assert ticket["booking"]["slot_id"] is None
    assert [slot for _, slot in stored(tools_state)] == [None]


@pytest.mark.parametrize(
    "texts",
    [
        ["If my driver is free, book Monday morning for the service."],
        ["Agar driver free hai toh Monday subah service book kar do."],
        ["Book Monday morning for the service once the insurance approves the claim."],
        ["Please book a service for Monday morning, subject to my manager's approval."],
        ["Monday subah service book kar do, warranty mein cover ho toh."],
        ["सोमवार सुबह सर्विस बुक कर दीजिए, वारंटी में कवर हो तो।"],
        ["Book a service for Monday morning.", "If the warranty covers it, that is."],
        ["Book a service for Monday morning.", "Only when the insurance approves."],
        ["Monday subah service book kar do.", "Abhi book na karna please."],
        ["सोमवार सुबह सर्विस बुक कर दीजिए।", "अभी बुक न करें।"],
        ["Please book a service for Monday morning.", "Don't put me down for it yet."],
        ["Please book a service for Monday morning.", "Do not make the booking until I say so."],
        ["मुझे सर्विस नहीं करानी, सोमवार सुबह।"],
        ["Skip the service this time, Monday morning."],
        ["Service nahi karwani.", "Monday subah."],
        ["I don't want a service.", "Monday morning."],
    ],
)
async def test_reviewer_consent_cases_hold(agent, tools_state, texts):
    ticket = await process(agent, [customer(text, KNOWN) for text in texts])
    assert ticket["booking"]["slot_id"] is None
    assert stored(tools_state) == [("C0001", None)]


@pytest.mark.parametrize(
    "texts",
    [
        ["Please book a service for Monday morning unless there's a problem on your side."],
        ["Please book a service for Monday morning. Don't lock the car's steering, the key is faulty."],
        ["Tuesday ko book mat karo, Monday subah service book karo."],
        ["मंगलवार को बुक मत कीजिए, सोमवार सुबह सर्विस बुक कीजिए।"],
        ["I'll give my rating after the service is done, please book Monday morning service."],
        ["Monday subah service book kar do, agar slot khali ho toh."],
        ["Book a service on Monday morning, if the workshop is free then."],
    ],
)
async def test_reviewer_ordinary_requests_still_book(agent, tools_state, texts):
    ticket = await process(agent, [customer(text, KNOWN) for text in texts])
    assert ticket["booking"]["slot_id"] == MON_AM
    assert ticket["escalation"]["escalate"] is False


@pytest.mark.parametrize(
    "text",
    [
        "मैं गूगल पर आपका रिव्यू लिख दूँगा, बहुत खराब सर्विस है।",
        "This is bullshit, you charged me twice.",
        "What the fuck, my car is still not ready after three days.",
        "I'll write a review online about your good for nothing staff.",
        "I'll post the invoice in every review group I can find.",
    ],
)
async def test_reviewer_anger_cases_escalate(agent, tools_state, text):
    ticket = await process(agent, [customer(text, KNOWN)])
    assert ticket["escalation"] == {"escalate": True, "reason": "angry"}


@pytest.mark.parametrize(
    "text",
    [
        "I'll post the bill online for my company's reimbursement portal.",
        "I will upload the invoice online for my insurance claim, please send it.",
        "We will put the photos of the new car on social media, thanks!",
        "Aaj traffic bakwas hai, thoda late aaunga.",
        "ट्रैफिक बकवास है, थोड़ा देर से आऊंगा।",
    ],
)
async def test_reviewer_ordinary_statements_do_not_escalate(agent, tools_state, text):
    ticket = await process(agent, [customer(text, KNOWN)])
    assert ticket["escalation"] == {"escalate": False, "reason": "none"}


# ---------------------------------------------------------------- independent review, round 2
@pytest.mark.parametrize(
    "messages",
    [
        # The contract: customer_id is null "if the customer cannot be identified", and booked means
        # the requested slot was free and booked. No identity claim here conflicts with a new
        # customer, so each books with a null customer_id, as the official D045 does.
        [customer("Please book a service for Monday morning.")],
        [customer("This is urgent, please book a service for Monday morning.")],
        [customer("This is Urgent Please book a service Monday morning.")],
        [customer("I am Super Busy, book a service for Monday morning.")],
        [customer("Hi, this is Kia Seltos owner, please book a service Monday morning.")],
        [
            customer("Monday morning service please."),
            dealer("May I have your name?"),
            customer("Rather not say. Just book Monday morning."),
        ],
        [
            customer("Monday morning service please."),
            dealer("Which model name is it?"),
            customer("Seltos. Please book it."),
        ],
        [
            customer("Monday morning service please."),
            dealer("Our service advisor's name is Vinod."),
            customer("Great, please book Monday morning."),
        ],
    ],
)
async def test_an_unidentified_customer_without_a_conflicting_claim_books(agent, tools_state, messages):
    ticket = await process(agent, messages)
    assert ticket["customer_id"] is None and ticket["booking"]["slot_id"] == MON_AM
    assert stored(tools_state) == [(None, MON_AM)]


@pytest.mark.parametrize(
    "text",
    [
        "I'm Rahul Fernandez, please book a service for Monday morning.",
        "I am Fernandes Rahul, please book a service for Monday morning.",
        "My name is Anjali Malhotra, please book a service for Monday morning.",
    ],
)
async def test_a_name_that_may_be_on_file_holds(agent, tools_state, text):
    ticket = await process(agent, [customer(text)])
    assert ticket["booking"]["slot_id"] is None


@pytest.mark.parametrize(
    "texts",
    [
        ["Book a service for Monday morning.", "If you include the free pickup."],
        ["Book a service for Monday morning.", "If you waive the labour charge, that is."],
        ["Monday subah service book kar do.", "Agar aap pickup free doge toh."],
        ["सोमवार सुबह सर्विस बुक कर दीजिए।", "अगर आप पिकअप फ्री देंगे तो।"],
        ["Service mat karna, Monday subah sirf gaadi dekhne aaunga."],
    ],
)
async def test_round_two_consent_cases_hold(agent, tools_state, texts):
    ticket = await process(agent, [customer(text, KNOWN) for text in texts])
    assert ticket["booking"]["slot_id"] is None


@pytest.mark.parametrize(
    "texts",
    [
        ["Monday subah service book kar do, koi problem ho toh call karna."],
        ["सोमवार सुबह सर्विस बुक कर दीजिए, कोई दिक्कत हो तो फोन कीजिए।"],
        ["Monday subah ho jaye toh best hai, service book kar do."],
        ["Monday subah service book kar do, parts mile toh brake pad bhi badal dena."],
        ["Please book a service for Monday morning.", "If anything else is needed, let me know."],
        ["Please book a service for Monday morning.", "If I'm late, I'll message you."],
        ["Monday subah service book kar do.", "Agar kuch aur lage toh bata dena."],
        ["Please book a service for Monday morning. If there is any issue, call me."],
        ["App se book nahi ho raha, aap Monday subah service book kar do."],
        ["I don't book online usually, please book a service for Monday morning."],
        ["Please book a service for Monday morning. Don't hold the car after the service, I'll collect it."],
        ["Monday subah service book kar do.", "Car wash service mat karna."],
        ["Fucking traffic, I'll be 15 minutes late for my service. Please book Monday morning."],
    ],
)
async def test_round_two_ordinary_requests_still_book(agent, tools_state, texts):
    ticket = await process(agent, [customer(text, KNOWN) for text in texts])
    assert ticket["booking"]["slot_id"] == MON_AM
    assert ticket["escalation"]["escalate"] is False


async def test_accepting_an_offer_after_declining_books(agent, tools_state):
    ticket = await process(
        agent,
        [
            customer("Service nahi karwani abhi.", KNOWN),
            {"text": "Monday subah ka slot khali hai, book kar doon?", "sender": "dealer", "phone": KNOWN},
            customer("Haan, kar do.", KNOWN),
        ],
    )
    assert ticket["booking"]["slot_id"] == MON_AM


@pytest.mark.parametrize(
    "text",
    [
        "That was fucking fast, thanks guys, great job.",
        "WTF that's cheap, please send the quote.",
        "I'll write back about your quote tomorrow.",
        "I'll tell my wife about your exchange offer and confirm.",
        "You guys deserve a great review, I'll post one on every review site!",
        "I'll share your number in all our society groups, you did great work.",
        "मैं ऑनलाइन पेमेंट डाल दूँगा, लिंक भेज दीजिए।",
    ],
)
async def test_round_two_ordinary_statements_do_not_escalate(agent, tools_state, text):
    ticket = await process(agent, [customer(text, KNOWN)])
    assert ticket["escalation"] == {"escalate": False, "reason": "none"}


@pytest.mark.parametrize(
    "text",
    [
        "You overcharged me, I'll give you one star on Google.",
        "I'm going to tweet about this overcharge and tag your company.",
        "Bakwas service hai, three days ho gaye aur car ready nahi hai.",
    ],
)
async def test_round_two_anger_escalates(agent, tools_state, text):
    ticket = await process(agent, [customer(text, KNOWN)])
    assert ticket["escalation"] == {"escalate": True, "reason": "angry"}


# ---------------------------------------------------------------- independent review, round 3
@pytest.mark.parametrize(
    "texts",
    [
        ["If the warranty covers it, call me and book Monday morning for the service."],
        ["Agar insurance approve ho jaye toh mujhe call karke Monday subah service book kar dena."],
        ["अगर बीमा पास हो जाए तो बताकर सोमवार सुबह सर्विस बुक कर दीजिए।"],
        ["Monday subah service chahiye. Warranty mein cover ho toh bata dena aur book kar dena."],
        ["Book a service for Monday morning.", "If you can match the other dealer's price."],
    ],
)
async def test_round_three_conditions_hold(agent, tools_state, texts):
    ticket = await process(agent, [customer(text, KNOWN) for text in texts])
    assert ticket["booking"]["slot_id"] is None


@pytest.mark.parametrize(
    "messages",
    [
        [
            customer("I don't want a service.", KNOWN),
            {"text": "Are you sure you don't want the service?", "sender": "dealer", "phone": KNOWN},
            customer("Yes, I'm sure. Monday morning I'll just drop by to show the car.", KNOWN),
        ],
        [
            customer("Service nahi karwani.", KNOWN),
            {"text": "Pakka?", "sender": "dealer", "phone": KNOWN},
            customer("Haan pakka. Monday subah bas gaadi dikhane aaunga.", KNOWN),
        ],
        [
            customer("Service nahi karwani.", KNOWN),
            customer("Booking mat karna, Monday subah bas gaadi dikhane aaunga.", KNOWN),
        ],
    ],
)
async def test_a_confirmed_refusal_stays_declined(agent, tools_state, messages):
    ticket = await process(agent, messages)
    assert ticket["booking"]["slot_id"] is None


@pytest.mark.parametrize(
    ("name", "slot"),
    [
        # A full name nobody on file is close to: a new customer.
        ("Aravind Varghese.", MON_AM),
        # A surname on a full directory page could hide the customer beyond the cap: unresolved.
        ("Aravind Patel.", None),
    ],
)
async def test_a_new_plate_and_a_stated_name(agent, tools_state, name, slot):
    ticket = await process(
        agent,
        [
            customer("New here. Please book a service for my Seltos KA03ZZ9911 on Monday morning."),
            dealer("May I have your name?"),
            customer(name),
        ],
    )
    assert ticket["customer_id"] is None and ticket["booking"]["slot_id"] == slot


@pytest.mark.parametrize(
    "messages",
    [
        [customer("My name is Deepa Iyar, please book a service for Monday morning.")],
        [customer("Mera naam Deepa Iyar hai, Monday subah service book kar do.")],
        [customer("My name is Gurpreet Kahn, please book a service for Monday morning.")],
        [
            customer("Need a service Monday morning."),
            dealer("Your name please?"),
            customer("Arjun Nayr."),
            customer("Please book it."),
        ],
    ],
)
async def test_a_one_letter_typo_of_an_existing_name_holds(agent, tools_state, messages):
    ticket = await process(agent, messages)
    assert ticket["booking"]["slot_id"] is None


@pytest.mark.parametrize(
    "text",
    [
        "Fuck you guys, never coming back.",
        "WTF is this answer? Bullshit.",
        "Good morning. I'll write about your workshop on every review site today.",
        "The service used to be great. Now I'll post about your staff on Google for everyone to see.",
    ],
)
async def test_round_three_anger_escalates(agent, tools_state, text):
    ticket = await process(agent, [customer(text, KNOWN)])
    assert ticket["escalation"] == {"escalate": True, "reason": "angry"}


@pytest.mark.parametrize(
    "texts",
    [
        ["Damn, I'm still not ready to leave, can we do Monday morning instead? Please book it."],
        ["Shit, I waited too long to book, please book a service for Monday morning."],
        ["Bloody hell, I'm waiting at the bus stop. Please book a service for Monday morning."],
        ["Please book a service for Monday morning.", "If you could also check the wipers that'd be great."],
    ],
)
async def test_round_three_ordinary_requests_book_without_escalation(agent, tools_state, texts):
    ticket = await process(agent, [customer(text, KNOWN) for text in texts])
    assert ticket["booking"]["slot_id"] == MON_AM
    assert ticket["escalation"]["escalate"] is False


# ------------------------------------------------- release gate: unless, bare time after deferral
@pytest.mark.parametrize(
    "texts",
    [
        ["Please book a service for Monday morning unless it is too costly."],
        ["Book Monday morning for the service unless my company rejects the claim."],
        ["Monday subah service book kar do, jab tak budget se zyada na ho."],
        [
            "Please book a service for Monday morning.",
            "Don't book it until I check my calendar.",
            "Monday morning.",
        ],
        ["Monday subah service book kar do.", "Abhi book mat karna, pehle confirm karunga.", "Monday subah."],
        ["सोमवार सुबह सर्विस बुक कर दीजिए।", "अभी बुक न करें, पहले देख लूँ।", "सोमवार सुबह।"],
    ],
)
async def test_an_exception_or_a_bare_time_after_deferral_does_not_authorize(agent, tools_state, texts):
    ticket = await process(agent, [customer(text, KNOWN) for text in texts])
    assert ticket["booking"]["slot_id"] is None
    assert stored(tools_state) == [("C0001", None)]


async def test_a_bare_time_after_deferral_answered_to_the_dealer_does_not_authorize(agent, tools_state):
    ticket = await process(
        agent,
        [
            customer("Please book a service for Monday morning.", KNOWN),
            customer("Wait until I confirm with my boss.", KNOWN),
            {"text": "Which time should I note?", "sender": "dealer", "phone": KNOWN},
            customer("Monday morning.", KNOWN),
        ],
    )
    assert ticket["booking"]["slot_id"] is None


@pytest.mark.parametrize(
    "texts",
    [
        ["Please book a service for Monday morning unless there's a problem on your side."],
        ["Please book a service for Monday morning unless you're full."],
        [
            "Please book a service for Monday morning.",
            "Don't book until I check.",
            "Checked, please book Monday morning.",
        ],
        # Deferring the choice of time is answered by the time itself.
        ["I need a service, I'll tell you the time later.", "Monday morning, please book it."],
    ],
)
async def test_a_dealer_side_exception_or_an_explicit_go_ahead_books(agent, tools_state, texts):
    ticket = await process(agent, [customer(text, KNOWN) for text in texts])
    assert ticket["booking"]["slot_id"] == MON_AM

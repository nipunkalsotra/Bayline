"""Identity across channels, numbers and transcripts, through the real request path."""

from tests.conftest import thread


async def test_second_registered_number_on_sms_still_resolves_the_customer(agent):
    body = thread(
        [
            {"text": "Seltos ki service book karni hai", "phone": "+917232425978"},
            {"text": "Ji sir, kaunsa din?", "sender": "dealer", "phone": "+917232425978"},
            {
                "text": "Ye mera dusra number hai. KA05 RY 5217 wali Seltos, Thursday dopahar kar do",
                "channel": "sms",
                "phone": "+910000000000",
            },
        ],
        now="2027-01-19T09:00:00+05:30",
    )
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["customer_id"] == "C0001"
    assert ticket["vehicle"] == {"model": "Kia Seltos", "reg_number": "KA05RY5217"}
    assert ticket["requested_slot"] == {"date": "2027-01-21", "window": "afternoon"}


async def test_unknown_number_and_unknown_car_stay_null(agent):
    body = thread(
        [
            {
                "text": "Hi, I moved here recently. 2019 Hyundai Creta, TS09 EK 4471. Slot Thursday evening?",
                "phone": "+919000012345",
            }
        ],
        now="2027-01-19T09:00:00+05:30",
    )
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["customer_id"] is None
    assert ticket["vehicle"] == {"model": "Hyundai Creta", "reg_number": "TS09EK4471"}
    assert ticket["booking"]["status"] == "booked"


async def test_voice_note_transcript_with_a_dictated_registration(agent):
    body = thread(
        [
            {
                "type": "voice_note_transcript",
                "text": "haan hello wo meri seltos hai ke a zero five aar wai five two one seven "
                "uska status kya hai kab tak milegi",
            }
        ],
        now="2027-01-19T09:00:00+05:30",
    )
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["customer_id"] == "C0001"
    assert ticket["vehicle"]["reg_number"] == "KA05RY5217"
    assert ticket["intent"] == "status_query"


async def test_multi_day_hinglish_correction_across_channels(agent):
    body = thread(
        [
            {
                "text": "Seltos ki servicing karwani hai, Wednesday dopahar chalega?",
                "ts": "2027-01-18T09:00:00+05:30",
            },
            {
                "text": "Ji sir, Wednesday afternoon available hai.",
                "sender": "dealer",
                "ts": "2027-01-18T09:20:00+05:30",
            },
            {
                "text": "Wednesday nahi ho payega, Thursday kar do same time",
                "channel": "sms",
                "ts": "2027-01-19T08:40:00+05:30",
            },
        ],
        now="2027-01-19T09:00:00+05:30",
    )
    ticket = (await agent.post("/process", json=body)).json()
    assert ticket["requested_slot"] == {"date": "2027-01-21", "window": "afternoon"}
    assert ticket["booking"]["slot_id"] == "S0121A"
    assert ticket["intent"] == "service_booking"

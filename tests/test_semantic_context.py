import json

from agent.semantic_context import FIELDS, SemanticContext, ground_context, prompt
from agent.llm import ModelAdapter
from agent.settings import Settings
from tests.conftest import conversation, thread
from tests.test_model_adapter import FakeProvider, FakeResponse
from agent.contracts import Thread
from agent.workflow import process_thread
import httpx


def reading(**kwargs):
    base = dict(intent=None, issue_category=None, mood=None, escalation=None, sales_interest=None, consent="unclear", refs={k: [] for k in FIELDS})
    base.update(kwargs)
    return SemanticContext.model_validate(base)


def test_semantic_references_across_turns():
    c = conversation([{"sender":"dealer","text":"Would you like to sell your old car?"}, {"text":"Yes please"}])
    r = reading(sales_interest="exchange", refs={**{k: [] for k in FIELDS}, "sales_lead":[0,1]})
    g = ground_context(r,c)
    assert g.value("sales_lead") == (True,"exchange")
    assert g.evidence["sales_lead"].quote == "Yes please"
    assert g.context["refs"]["sales_lead"] == [0,1]


def test_dealer_only_and_invented_refs_fail():
    c = conversation([{"sender":"dealer","text":"Would you like to sell your old car?"}, {"text":"No thanks"}])
    for ids in ([0], [999], [1,1], [-1]):
        g = ground_context(reading(sales_interest="exchange", refs={**{k: [] for k in FIELDS}, "sales_lead":ids}),c)
        assert g.value("sales_lead") is None
        assert "sales_lead" in g.rejected


def test_prompt_preserves_turn_order_and_redacts_phone():
    c = conversation(["Call me at +919876543210", {"sender":"dealer","text":"What about Thursday?"}, "Yes, but only after I confirm."])
    p = json.loads(prompt(c))
    assert [m[0] for m in p['turns']] == ["customer", "dealer", "customer"]
    assert "919876543210" not in json.dumps(p)
    assert "but only after I confirm" in json.dumps(p)


async def test_semantic_model_cannot_authorize_booking(transport, tools_state):
    body = thread([{"sender":"dealer","text":"We have Thursday morning available."}, {"text":"I will confirm later."}])
    cfg=Settings(LLM_ROUTING="semantic_c", MOCK_TOOLS_URL="http://mock-tools", LLM_API_KEY="", REQUEST_BUDGET_S=60)
    c=conversation([{"sender":"dealer","text":"We have Thursday morning available."}, {"text":"I will confirm later."}])
    ids=[i for i,x in enumerate(c.clauses) if x.operative]
    r=reading(intent="service_booking", consent="confirmed", refs={**{k: [] for k in FIELDS}, "intent":ids[-1:]})
    adapter=ModelAdapter(cfg, client=FakeProvider(FakeResponse(r.model_dump_json(), (100,50))))
    async with httpx.AsyncClient(transport=transport,base_url="http://mock-tools") as client:
        ticket, trace=await process_thread(Thread.model_validate(body),client,cfg,adapter)
    assert ticket.usage.llm_calls == 1
    assert ticket.booking.slot_id is None
    assert len(tools_state.TICKETS)==1
    assert tools_state.TICKETS[0]['slot_id'] is None
    assert set(transport.counts) <= {"/customer_lookup","/slot_availability","/create_ticket"}
    assert trace.semantic_context['consent']=="confirmed"


async def test_semantic_model_cannot_remove_mandatory_escalation(transport, tools_state):
    body=thread([{"text":"My brakes failed while driving."}])
    cfg=Settings(LLM_ROUTING="semantic_c", MOCK_TOOLS_URL="http://mock-tools", LLM_API_KEY="", REQUEST_BUDGET_S=60)
    r=reading(escalation="none", refs={**{k: [] for k in FIELDS}, "escalation":[0]})
    adapter=ModelAdapter(cfg, client=FakeProvider(FakeResponse(r.model_dump_json(), (100,50))))
    async with httpx.AsyncClient(transport=transport,base_url="http://mock-tools") as client:
        ticket,trace=await process_thread(Thread.model_validate(body),client,cfg,adapter)
    assert ticket.escalation.escalate
    assert tools_state.TICKETS[0]['escalate']

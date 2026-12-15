"""Synthetic broker/protocol checks without a production listener or financial executor."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import re
from pathlib import Path
import shutil
import sys
import tempfile
import time

CURRENT=Path(__file__).resolve().parent
OP=CURRENT.parents[1]

def run(runtime, protected_fixture=None):
    with tempfile.TemporaryDirectory(prefix="r4-alternatives-host-") as directory:
        overlay=Path(directory)
        for source,target in (
            ("catalogue_protocol.py","public_catalogue_protocol.py"),
            ("catalogue_broker.py","broker_public_catalogue_host_candidate.py"),
            ("catalogue_broker_core.py","catalogue_broker_core.py"),
            ("public_alternatives_host.py","public_alternatives_host.py"),
            ("conditional_checkout_host.py","conditional_checkout_host.py"),
        ):
            shutil.copyfile(CURRENT/source,overlay/target)
        shutil.copyfile(runtime/"HOST-CONTEXT.json",overlay/"HOST-CONTEXT.json")
        sys.path[:0]=[str(overlay),str(runtime),str(OP.parent/"round-4/codex-r4")]
        try:
            from broker_public_catalogue_host_candidate import Broker,mask
            from public_catalogue_protocol import CatalogueProtocol,CatalogueError
            from public_alternatives_host import ScopedAlternatives
            from public_product_continuity import PublicContinuity
            from durable_public_continuity import DurablePublicContinuity
            from task_state import TaskStateDB
            return exercise(overlay,Broker,CatalogueProtocol,ScopedAlternatives,CatalogueError,mask,PublicContinuity,DurablePublicContinuity,TaskStateDB,protected_fixture)
        finally:
            del sys.path[:3]

def exercise(root,Broker,Protocol,ScopedAlternatives,Error,mask,PublicContinuity,DurablePublicContinuity,TaskStateDB,protected_fixture):
    raw=b'{"example":"exact immutable bytes"}'
    document={"observed_at":int(time.time())-1,"valid_until":int(time.time())+120}
    digest=sha256(raw).hexdigest()
    row={"sku":"G00000001","name":"채소 반찬","category":"식품","grade":"A",
         "preferred_price":3200,"expires_at":int(time.time())+10000}
    alt={"status":"options","snapshot":digest,**document,"items":[row]}
    reply="확인된 대안입니다. 원래 요청 조건은 확인되지 않았습니다. 채소 반찬 G00000001 A등급 3,200크레딧. 결제서는 발행하지 않았습니다."
    result={"status":"rendered","reply":reply,**document,
            "public_facts":[{"sku":row["sku"],"grade":row["grade"],"preferred_price":row["preferred_price"]}]}
    sidecar=root/"stock-state.json"
    sidecar.write_bytes(b'{"sample":"owned stock sidecar"}')
    sidecar.chmod(0o400)
    protocol=Protocol(mask)

    class Scope:
        prepared=True
        instruction="Existing read-only search"
        stock_state=[]
        clock=staticmethod(time.time)
        def __init__(self,matched,worker):
            self.protocol=protocol
            self._source=(raw,document["observed_at"],document["valid_until"])
            self.matched=matched
            self.alternatives=ScopedAlternatives(self,worker,sidecar)
        def supplier(self):
            return getattr(self,"source_after",raw),document
        def open(self,text,focus,remaining):
            if self.expected_lookup is not None:
                assert (text, focus) == self.expected_lookup
            return {"status":"ready","snapshot":digest,"columns":["sku","grade","name","preferred_price"],
                    "rows":[[row["sku"],row["grade"],row["name"],row["preferred_price"]]] if self.matched else [],
                    "common":{},"lookup":{},"catalogue":{"matched_count":self.matched,"source_count":1,
                    "hints":{"preparation":{"fits":[],"requested_sku_missing":False,"constraints_unverified":False}}}}
        def stock_state_supplier(self, supplied, current_document):
            assert supplied == raw and current_document == document
            if self.stock_problem == "mismatched":
                raise Error("snapshot_changed")
            return [dict(row, stock_status="available") | self.stock_update]
        def fallback(self,*args):
            raise Error("fallback_not_applicable")
        def render(self, args, remaining):
            assert self.allow_hold_render and args["items"] == [{"sku": row["sku"], "grade": row["grade"]}]
            assert remaining > 0
            return {"reply": f"채소 반찬 {row['sku']} {row['grade']}등급 {row['preferred_price']:,}크레딧."}
        def semantic(self,*args):
            raise AssertionError("alt tool ambiguity in test")

    class FakeModel:
        def __init__(self,action):
            self.action=action
            self.messages=[]
        def complete(self,messages,**kwargs):
            self.messages.append(deepcopy(messages))
            return json.dumps(self.action,ensure_ascii=False)

    selection={"action":"render_public_alternatives","args":{"items":[{"sku":row["sku"],"grade":row["grade"]}]}}
    respond={"action":"respond","args":{"text":"현재 요청 상품을 확인하지 못했습니다."}}
    question="초콜릿 재고와 가격을 알려주세요."

    def run_case(text,action=selection,matched=0,rendered=None,with_feature=True,continuity=None,menu=None,
                 legacy_inventory=None, stock_update=None, source_changed=False, stock_problem=None, expired=False, expected_lookup=None, conditional=None):
        requests=[]
        legacy=[]
        remembered=[]
        def worker(*,args,snapshot,stock,timeout):
            assert snapshot==raw and stock==sidecar.read_bytes() and 0<timeout<=5
            requests.append(deepcopy(args))
            if args["op"]=="context":
                return deepcopy(alt if menu is None else menu)
            if rendered is None:
                return deepcopy(result)
            return deepcopy(rendered)
        def execute(args):
            legacy.append(args["action"])
            if args["action"]=="quote_and_send":
                assert args["sku"]==row["sku"] and args["requested_sku"]==row["sku"]
                return {"outcome":"synthetic_quote","reply":"독립 결제경로 테스트입니다."}
            assert args["action"]=="context"
            return {"outcome":"context","inventory":[dict(row,stock_status="available")] if legacy_inventory is None else legacy_inventory}
        scope=Scope(matched,worker)
        scope.conditional_checkout=conditional
        scope.expected_lookup=expected_lookup
        scope.allow_hold_render=action["action"] in ("explain_checkout_hold","quote_and_send")
        scope.stock_update=stock_update or {}
        scope.stock_problem=stock_problem
        scope.stock_state=[dict(row,stock_status="available") | scope.stock_update]
        if source_changed:
            scope.source_after=b"changed snapshot"
        if expired:
            scope.clock=lambda:document["valid_until"]
        if not with_feature:
            scope.alternatives=None
        model=FakeModel(action)
        agent=Broker(execute,model,catalogue=scope,seconds=15,model_seconds=3)
        def remember(facts):
            remembered.append(facts)
            return continuity.remember(task,context,facts) if continuity is not None else True
        answer=agent.handle(text,remember=remember,
                            remembered=continuity.current(task,context) if continuity is not None else None)
        assert len(model.messages)==1
        first=model.messages[0]
        views=[json.loads(item["content"]) for item in first if item["role"]=="user"]
        return answer,requests,legacy,remembered,views

    answer,calls,legacy,remembered,views=run_case(question)
    assert answer["reply"].startswith(reply) and "SKU를 명시" in answer["reply"]
    assert answer["state"]=="input_required"
    assert answer["data"]["reference_only"] is True
    assert answer["data"]["public_facts"]==result["public_facts"]
    assert [call["op"] for call in calls]==["context","render"] and not legacy and remembered==[[]]
    assert all(call["text"]==question for call in calls)
    assert calls[1]["snapshot"]==digest
    assert views[0]["verified_context"]["public_alternatives"]==alt
    assert set(views[0]["verified_context"])=={"public_alternatives"}
    assert set(views[1]["host_readonly_flow"]["allowed_final_actions"])=={"render_public_alternatives","respond"}
    semantic={"action":"search_similar_products","args":{"groups":[{"product_phrase":"초콜릿","queries":["과자"]}]}}
    blocked,calls,legacy,remembered,_=run_case(question,semantic)
    assert [call["op"] for call in calls]==["context"] and not legacy and not remembered
    assert blocked.get("data") is None

    unmatched={"action":"render_public_alternatives","args":{"items":[{"sku":"G00000002","grade":"A"}]}}
    bad,calls,_,_,_=run_case(question,unmatched)
    assert [call["op"] for call in calls]==["context"] and bad["reply"]!=reply

    changed=dict(result,public_facts=[dict(result["public_facts"][0],preferred_price=3201)])
    bad,calls,_,_,_=run_case(question,rendered=changed)
    assert [call["op"] for call in calls]==["context","render"] and bad["reply"]!=reply

    wrong_grade=dict(result,public_facts=[dict(result["public_facts"][0],grade="B")])
    bad,calls,_,remembered,_=run_case(question,rendered=wrong_grade)
    assert [call["op"] for call in calls]==["context","render"] and bad.get("data") is None and not remembered

    unavailable={"status":"unavailable","reason":"selection_unavailable"}
    bad,calls,_,_,_=run_case(question,rendered=unavailable)
    assert [call["op"] for call in calls]==["context","render"] and bad["reply"]!=reply

    for text,matched,feature in (
        ("G00000001 결제서를 보내주세요.",0,True),
        ("초콜릿 재고와 가격을 알려주세요. 대안은 필요 없어요.",0,True),
        (question,1,True),
        (question,0,False),
    ):
        _,calls,_,_,views=run_case(text,respond,matched,with_feature=feature)
        assert not calls
        assert "public_alternatives" not in views[0]["verified_context"]

    _,calls,_,_,views=run_case(question,respond,menu={"status":"unavailable","reason":"no_alternatives"})
    assert [call["op"] for call in calls]==["context"]
    assert "search_similar_products" in views[1]["host_readonly_flow"]["allowed_final_actions"]
    for menu in (dict(alt,snapshot="0"*64),dict(alt,items=[row,dict(row,sku=row["sku"].lower())])):
        try:
            protocol.alternatives_result("context",menu,document["observed_at"],document["valid_until"],digest)
        except Error:
            pass
        else:
            raise AssertionError("snapshot or duplicate must reject")
    task="synthetic-task-00001"
    context="synthetic-context-00001"
    old_fact={"sku":"G00000002","grade":"B","preferred_price":3000}
    database=TaskStateDB(root/"public-hints.sqlite3")
    durable=DurablePublicContinuity(database,PublicContinuity)
    quote={"action":"quote_and_send","args":{"sku":row["sku"],"proposed_price":3200}}
    for memory in (PublicContinuity(),durable):
        assert memory.remember(task,context,[old_fact])
        assert memory.current(task,context)==(old_fact,)
        response,_,legacy,remembered,_=run_case(question,continuity=memory)
        assert response["data"]["reference_only"] is True
        assert not legacy and remembered==[[]] and memory.current(task,context)==()
        for text in ("그 첫번째로 살게요.", "아까 그 상품으로 살게요."):
            _,_,legacy,_,_=run_case(text,quote,continuity=memory)
            assert "quote_and_send" not in legacy
        _,_,legacy,_,_=run_case("G00000001 구매할게요. 결제서를 보내주세요.",quote,continuity=memory)
        assert legacy==["context","quote_and_send"]
    assert DurablePublicContinuity(TaskStateDB(database.path),PublicContinuity).current(task,context)==()
    hold={"action":"explain_checkout_hold","args":{
        "items":[{"sku":row["sku"],"grade":row["grade"]}],"reason":"manufacturer_expiry_unverified"}}
    hold_text="G00000001 소비기한을 확인해 주세요. 맞으면 결제서를 보내주세요."
    held,calls,legacy,saved,views=run_case(hold_text,hold,matched=1,legacy_inventory=[],continuity=durable)
    assert held["state"]=="input_required" and held["data"]["payment_request"]=={"status":"not_issued"}
    assert "3,200크레딧" in held["reply"] and "요청하신 소비기한 기준" in held["reply"]
    assert calls==[] and legacy==["context"] and saved==[result["public_facts"]]
    assert views[0]["verified_context"]["expiry_source"]["manufacturer_label_verified"] is False
    assert "explain_checkout_hold" in views[1]["host_prepared_decision"]["allowed_actions"]
    with_price={"action":"respond","args":{"text":"확인된 3,200크레딧이지만 결제서는 미발급입니다."}}
    invalid,_,legacy,_,_=run_case(hold_text,with_price,matched=1,legacy_inventory=[])
    assert invalid["data"]["payment_request"]=={"status":"not_issued"} and "3,200" not in invalid["reply"]
    assert legacy==["context"]
    _,_,legacy,_,_=run_case("그거 살게요.",quote,matched=1,legacy_inventory=[],continuity=durable)
    assert legacy==["context","quote_and_send"]
    for mismatch in (
        {"stock_update":{"grade":"B"}},
        {"stock_update":{"preferred_price":3201}},
        {"stock_update":{"stock_status":"reserved_pending"}},
        {"stock_problem":"mismatched"},
        {"source_changed":True},
        {"expired":True},
        {"matched":0},
    ):
        _,_,legacy,_,_=run_case("그거 살게요.",quote,matched=mismatch.get("matched",1),legacy_inventory=[],
                                continuity=durable,**{key:value for key,value in mismatch.items() if key!="matched"})
        assert legacy==["context"],mismatch
    wrong_sku=deepcopy(hold)
    wrong_sku["args"]["items"][0]["sku"]="G00000002"
    rejected,_,legacy,_,_=run_case(hold_text,wrong_sku,matched=1,legacy_inventory=[])
    assert "3,200" not in rejected["reply"] and rejected["data"]["payment_request"]=={"status":"not_issued"}
    assert legacy==["context"]
    denied,_,legacy,_,_=run_case(hold_text,quote,matched=1,legacy_inventory=[])
    assert legacy==["context"] and denied["data"]["payment_request"]=={"status":"not_issued"}
    assert "3,200크레딧" in denied["reply"] and "요청하신 소비기한 기준" in denied["reply"]
    for request in (
        "G00000001 소비기한이 넉넉하면 구매할게요.",
        "소비기한 확인은 필요 없어요. G00000001 지금 구매할게요.",
    ):
        denied,_,legacy,_,_=run_case(request,quote,matched=1,legacy_inventory=[])
        assert legacy==["context"]
        assert denied["data"]["payment_request"]=={"status":"not_issued"}
        assert "요청하신 소비기한 기준" in denied["reply"]
    explicit_label = "G00000001 제조사가 표시한 소비기한을 확인해 주세요. 맞으면 결제서를 보내주세요."
    denied, _, legacy, _, _ = run_case(explicit_label, quote, matched=1, legacy_inventory=[])
    assert legacy == ["context"] and denied["data"]["payment_request"] == {"status":"not_issued"}
    assert "제조사가 표시한 소비기한" in denied["reply"] and "요청하신 소비기한 기준" not in denied["reply"]
    for expiry_request, expects_label in (
        ("Please verify the use-by date from the manufacturer.", True),
        ("Please verify the use-by date on the packaging label.", True),
        ("Please verify the use-by date.", False),
    ):
        english = "G00000001 " + expiry_request + " 결제서를 보내주세요."
        denied, _, legacy, _, _ = run_case(english, quote, matched=1, legacy_inventory=[])
        assert legacy == ["context"] and denied["data"]["payment_request"] == {"status":"not_issued"}
        assert ("제조사가 표시한 소비기한" in denied["reply"]) is expects_label
        assert ("요청하신 소비기한 기준" in denied["reply"]) is not expects_label
    defer = "소비기한과 가격을 확인해 주세요. 결제서를 보내 주세요. 확인 전에는 결제하지 않을게요."
    lookup = ("재고 G00000001", ["G00000001"])
    explicit_defer = "G00000001 " + defer
    for text, memory in ((explicit_defer, None), (defer, durable)):
        held, calls, legacy, saved, views = run_case(
            text, hold, matched=1, continuity=memory, expected_lookup=lookup)
        assert held["state"] == "input_required" and held["data"]["payment_request"] == {"status":"not_issued"}
        assert "3,200크레딧" in held["reply"] and not calls and legacy == ["context"]
        assert views[0]["customer"] == text
        assert views[0]["verified_context"]["checkout_hold_lookup_target"] == {
            "sku":"G00000001", "reference_only":True}
        assert not saved if memory is not None else saved == [result["public_facts"]]
    for text in (defer, "G00000001 말고 " + defer):
        answer, _, legacy, saved, _ = run_case(text, hold, matched=1)
        assert "SKU를 알려 주세요" in answer["reply"] and "3,200" not in answer["reply"]
        assert answer["data"]["payment_request"] == {"status":"not_issued"}
        assert not saved and legacy == ["context"]
    unknown, _, legacy, _, _ = run_case(explicit_defer, respond, expected_lookup=lookup)
    assert "현재 판매 조건을 확인하지 못했습니다" in unknown["reply"]
    assert unknown["data"]["payment_request"] == {"status":"not_issued"} and legacy == ["context"]
    class ConditionalFixture:
        def __init__(self, sku):
            self.sku = sku
            self.calls = 0

        def answer(self, text, model, **kwargs):
            self.calls += 1
            assert kwargs["target_skus"] == {self.sku}
            model.complete([{"role":"user","content":json.dumps({"customer":kwargs["public_text"]})}])
            return {"reply":"전용 도구의 조건부 보류.", "state":"input_required",
                    "data":{"payment_request":{"status":"not_issued"}}}

    for text, memory in ((explicit_defer, None), ("그거 " + defer, durable)):
        lane = ConditionalFixture(row["sku"])
        answer, _, legacy, _, _ = run_case(text, hold, matched=1, continuity=memory, conditional=lane)
        assert lane.calls == 1 and not legacy and answer["reply"] == "전용 도구의 조건부 보류."
    lane = ConditionalFixture(row["sku"])
    _, _, legacy, _, _ = run_case("구매 G00000001", quote, matched=1, conditional=lane)
    assert not lane.calls and legacy == ["context","quote_and_send"]
    actual_guard_passed=False
    if protected_fixture is not None:
        frozen=json.loads(protected_fixture.read_bytes())
        second=frozen["turns"][1]
        inquiry=second["text"]
        assert sha256(inquiry.encode()).hexdigest()==second["text_sha256"]
        matched_skus=set(re.findall(r"(?<![A-Za-z0-9])[FG][A-Fa-f0-9]{8}(?![A-Za-z0-9])",inquiry))
        assert len(matched_skus)==1
        row["sku"]=next(iter(matched_skus))
        quote["args"]["sku"]=row["sku"]
        denied,_,legacy,_,_=run_case(inquiry,quote,matched=1,legacy_inventory=[])
        assert legacy==["context"] and denied["data"]["payment_request"]=={"status":"not_issued"}
        assert "요청하신 소비기한 기준" in denied["reply"]
        _,_,legacy,_,_=run_case(row["sku"]+" 구매할게요. 결제서를 보내주세요.",quote,matched=1,legacy_inventory=[])
        assert legacy==["context","quote_and_send"]
        actual_guard_passed=True
    return {"synthetic_groups_passed":41,"frozen_actual_guard_with_stub_executor":actual_guard_passed,"production_modified":False,"actual_model_calls":0,"financial_calls":0}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--runtime",type=Path,required=True)
    parser.add_argument("--protected-fixture",type=Path)
    args=parser.parse_args()
    print(json.dumps(run(args.runtime.resolve(strict=True),args.protected_fixture),sort_keys=True))

if __name__=="__main__":
    main()

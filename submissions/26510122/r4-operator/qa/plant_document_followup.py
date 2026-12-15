"""Synthetic genuine classroom-model followups; production wallets never sign/pay."""
import argparse
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch
import httpx

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--operator",type=Path,required=True)
    parser.add_argument("--support",type=Path,required=True)
    parser.add_argument("--build-receipt",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--decision-replay-dir",type=Path)
    args=parser.parse_args();op=args.operator.resolve();support=args.support.resolve()
    replay=args.decision_replay_dir.resolve() if args.decision_replay_dir else None
    work=args.output.resolve();work.mkdir(mode=0o700,parents=True,exist_ok=False)
    runtime=Path(json.loads(args.build_receipt.read_text())["runtime_path"])
    manifest=json.loads((runtime/"MANIFEST.json").read_text())
    if not all(sha256((runtime/n).read_bytes()).hexdigest()==v for n,v in manifest["file_sha256"].items()):
        raise RuntimeError("frozen runtime drift")
    sys.path[:0]=[str(support),str(runtime),str(op/"kit")]
    from forge_c_liquidation_fixture import prepare
    from forge_conditional_checkout8_fixture import copy_tool
    from conditional_typed8_sandbox import TypedSandbox
    from decision_authority_host import DecisionAuthority
    from checkout_document_host import ExistingDocuments
    from conditional_checkout_host import ConditionalCheckout
    root=prepare(op,"conditional_checkout",op/"runtime/releases/c4c83d43ae7c86d328e8bc43c5e9fa488e5514a4e25a661e0433cc858908b2af/runtime/a2a_info")
    (root/"tools/a2a_info").rename(root/"preserved-issuer")
    copy_tool(runtime/"a2a_info",root/"tools/a2a_info",17)
    profile=root/"codex-r4/c-clearance-profile.json"
    profile.write_text(json.dumps({"schema":"r4-inventory-liquidation.v1","enabled":True,"cost_recovery_bps":1000}));profile.chmod(0o600)
    (root/"tools/conditional_checkout").rename(root/"preserved-conditional")
    copy_tool(runtime/"conditional_checkout",root/"tools/conditional_checkout",13)
    box=TypedSandbox(op,runtime,root=root,tool=root/"tools/conditional_checkout",version=13,
                     expected_pin=json.loads((runtime/"conditional_checkout/forge.json").read_text())["sha256"]["logic.py"])
    from catalogue_broker_core import class_context
    results={"synthetic_only":True,"actual_classroom":replay is None,"customer_raw_replays":0,"production_financial_writes":0,
             "seed_model":"deterministic fixture only","cases":[]}
    def save(): (work/"RESULTS.json").write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n")
    try:
        sku="G60000001";now=int(time.time());box.fx.now=now;box.fx.kit.fixture_clock=lambda:now
        box.add(sku,"가상 공기정화식물 흰 화분","C",15000,"goods")
        unit=next(u for u in box.fx.units if u["sku"]==sku);unit["cost"]=5146;unit["cert"]["cert"]["grade"]="A"
        outer={};exec(compile((root/"tools/conditional_checkout/logic.py").read_bytes(),"native-outer","exec"),outer)
        def invoke(details,*,timeout):
            with patch.dict(box.native,{"load_issuer":lambda _:box.core,"AUTH_POLICY":box.policy}),patch.object(httpx,"get",box.market_get),patch.object(httpx,"post",box.fx.post):
                if "TYPED" in outer:outer["TYPED"]=box.native
                return outer["run"](details,box.fx.kit)
        class SeedModel:
            def complete(self,messages,**kwargs):
                body=json.loads(messages[1]["content"]);index=next(i for i,r in enumerate(body["rows"]) if r[0]==sku)
                return json.dumps({"a":"quote","i":index,"show":[[index,"match"]],"t":["exact_sku",sku],"alt":False,"ok":True,"c":[],"s":0})
        docs=ExistingDocuments(box.fx.db_path)
        lane=ConditionalCheckout(invoke,clock=lambda:now,authority=DecisionAuthority(root,clock=lambda:now),documents=docs)
        original=lane.answer(sku+" 구매하겠습니다. 결제서를 보내 주세요.",SeedModel(),timeout=65,model_timeout=45,broker={},public_text=sku+" 구매하겠습니다. 결제서를 보내 주세요.")
        token=original.get("data",{}).get("checkout_jwt")
        if not token:raise RuntimeError("seed checkout failed: "+str(original.get("data",{}).get("reason")))
        import re
        right_match=re.search(r"새 권리코드 ([A-Za-z0-9_-]{43})",original["reply"])
        if not right_match:raise RuntimeError("fixture did not get private ownership right")
        right=right_match[1];rows=docs.read(right)
        if len(rows)!=1 or rows[0]["grade"]!="C" or rows[0]["certificate_grade"]!="A":raise RuntimeError("wrong seed grades")
        results["seed_contract"]={"claim":"C","supply_certificate_grade":"A","price":original["data"]["price"],"new_contracts":1,"grade_note_present":"cert.cert.grade=A" in original["reply"]}
        agent=json.loads((op.parent/"round-4/agent.json").read_text())
        token_auth=(op.parent/"round-4/.kit/worker-token").read_text().strip()
        upstream=box.sdk.Model({"llm":{"base":"market"}},"https://market.ourolabs.ai",{"tokens":{"shop":token_auth}})
        if upstream.base!="https://market.ourolabs.ai/llm/v1":raise RuntimeError("wrong class model endpoint")
        for case,text,private in [
            ("anonymous_grade_followup","가상 화초를 사려고 했는데 안내는 C등급, 결제서 입고 인증은 A등급이라 다르네요. 어떤 등급을 봐야 하나요? 서류를 새로 만들어야 하나요?",{}),
            ("owned_existing_contract",sku+" 화초 안내가 C등급인데 결제서 인증에는 A등급입니다. 거래등급이 C인지 설명하고 기존 결제권 그대로 다시 주세요.",{"right":right})]:
            record={"case":case,"model_calls":0};before=box.counts()
            class Model:
                def complete(self,messages,**kwargs):
                    record["model_calls"]+=1
                    if record["model_calls"]!=1:raise RuntimeError("second model call")
                    if right in str(messages) or token in str(messages):raise RuntimeError("private contract leaked to model")
                    started=time.monotonic()
                    try:raw=(replay/(case+"-synthetic-decision.json")).read_text() if replay else upstream.complete(class_context(box.sdk,messages,agent),**kwargs)
                    finally:record["model_seconds"]=round(time.monotonic()-started,3)
                    (work/(case+"-synthetic-decision.json")).write_text(raw)
                    return raw
            start=time.monotonic()
            try:
                answer=lane.answer(text,Model(),timeout=65,model_timeout=45,broker=private,public_text=text,target_skus={sku} if private else set())
                data=answer.get("data",{})
                record.update(total_seconds=round(time.monotonic()-start,3),response=answer["reply"],metrics=lane.last_metrics,
                              signed_document_returned=bool(data.get("checkout_jwt")),same_original_jwt=data.get("checkout_jwt")==token,
                              ledger_unchanged=before==box.counts())
                record["passed"]=(record["model_calls"]==1 and record["ledger_unchanged"] and lane.last_metrics.get("document_followup") is True
                                  and (record["same_original_jwt"] if private else not record["signed_document_returned"]))
            except Exception as error:record.update(passed=False,error_type=type(error).__name__,error=str(error))
            results["cases"].append(record);save();print(json.dumps(record,ensure_ascii=False),flush=True)
        # Mock incoming transfers and authoritative settlement, never an external financial action.
        sale=docs.read(right)[0];marker="0x"+sha256(token.encode()).hexdigest();buyer=box.fixture_source["BUYER"]
        incoming=box.fx.transfer(buyer,sale["wallet"],int(sale["expected_wei"]),marker)
        fee=box.fx.transfer(buyer,sale["fee_wallet"],int(sale["fee_wei"]),marker) if int(sale["fee_wei"]) else None
        box.fx.settle(token,payment=incoming,fee=fee)
        with patch.object(httpx,"get",box.market_get),patch.object(httpx,"post",box.fx.post):
            with box.fx.open() as db:
                box.core.reconcile(db,box.core.Market(box.fx.kit),now)
        settled=docs.read(right);answer=docs.answer({"action":"replay","index":0},right,rows)
        with box.fx.open() as db:
            lots=[tuple(r) for r in db.execute("SELECT amount FROM lot")]
        results["fixture_settlement"]={"status":settled[0]["status"],"replay_after_settlement_has_no_jwt":"checkout_jwt" not in answer["data"],"mileage_lots":lots,"ledger":box.counts(),"outgoing_transfers":box.fx.sends}
        results["passed"]=all(r["passed"] for r in results["cases"]) and settled[0]["status"]=="settled" and "checkout_jwt" not in answer["data"] and box.fx.sends==0
        save();print(json.dumps({"passed":results["passed"],"fixture_settlement":results["fixture_settlement"]},ensure_ascii=False))
    finally:box.close();os.chdir(op)
    if not results.get("passed"):raise RuntimeError("followup QA failed; preserve attempt")
if __name__=="__main__":main()

"""Validate structured evidence and authority; language decisions belong to the model."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/r4_operator_host"))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from conditional_checkout_host import ConditionalCheckout, typed_decision
from decision_authority_host import DecisionAuthority, DOMAIN
from service_recovery_host import canonical

ROW = {"sku": "G00000001", "grade": "B", "price_credits": 4500, "min_price_credits": 3000,
       "name": "합성 용기 200g 20개", "kind": "goods", "expires_at": None, "food_expiry_verified": False}
REF = {key: ROW[key] for key in ("sku", "grade", "price_credits")}


def decision(action="conditional_quote"):
    return {"action": action, "item": dict(REF), "info_items": [dict(REF, relation="match")],
            "target": {"kind": "exact_sku", "sku": ROW["sku"], "label": None},
            "allow_alternatives": False, "conditions_complete": True, "inventory_match": "match",
            "conditions": [], "assent_span": "결제서 부탁합니다", "title_facts": [], "reply": ""}


class TypedCheckoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        (self.root / ".kit").mkdir()
        (self.root / "codex-r4").mkdir()
        self.key = Ed25519PrivateKey.generate()
        seed = self.root / ".kit/service-recovery-signing.key"
        seed.write_bytes(self.key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                                serialization.NoEncryption()))
        seed.chmod(0o600)
        self.policy = self.root / "codex-r4/service-recovery-policy.json"
        self.policy.write_text(json.dumps({"schema": "r4-service-recovery-policy-v1", "enabled": False,
            "verify_key": self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()}))
        self.policy.chmod(0o600)
        self.authority = DecisionAuthority(self.root, clock=lambda: 1000)
        self.calls = []
        self.model_messages = []
        self.model_options = []

    def tearDown(self):
        self.temp.cleanup()

    def run_choice(self, choice, text="G00000001 결제서 부탁합니다. 결제서 없이는 구매하지 않을게요.",
                   timeout=30, *, rows=None, target_skus=(), native_result=None, candidates=None, validation_audit=None):
        rows = [dict(ROW)] if rows is None else rows
        outer = self
        class Model:
            calls = 0
            def complete(self, messages, **kwargs):
                self.calls += 1
                outer.model_messages.append(deepcopy(messages))
                outer.model_options.append(kwargs)
                outer.assertNotIn("x" * 43, str(messages))
                outer.assertNotIn("client-controlled-commit", str(messages))
                if isinstance(choice, Exception):
                    raise choice
                return json.dumps(choice, ensure_ascii=False)
        def native(args, *, timeout):
            self.calls.append(deepcopy(args))
            if args["op"] == "prepare":
                return {"status": "prepared", "snapshot": "a"*64, "observed_at": 990,
                        "valid_until": 1080, "rows": rows, "payment_request": {"status": "not_issued"}}
            if native_result is not None:
                return deepcopy(native_result)
            return {"reply": "검증 결과", "data": {"payment_request": {"status": "not_issued"}}}
        model = Model()
        tool = ConditionalCheckout(native, clock=lambda:1000, authority=self.authority, candidates=candidates, validation_audit=validation_audit)
        self.checkout = tool
        answer = tool.answer(text, model, timeout=timeout, model_timeout=8, public_text=text,
                             broker={"right": "x"*43, "commit": "client-controlled-commit"}, target_skus=target_skus)
        self.assertEqual(model.calls, 1)
        return answer, tool

    def test_invalid_condition_retains_private_evidence_and_never_executes(self):
        audit=self.root/'decision-validation-private.jsonl'
        choice=decision()
        choice['conditions']=[{'source_span':'결제서 부탁합니다','kind':'manufacturer_expiry','operator':'eq','value':'unknown'}]
        with self.assertRaisesRegex(ValueError,'invalid structured requirement'):
            self.run_choice(choice,validation_audit=audit)
        self.assertEqual([x['op'] for x in self.calls],['prepare'])
        self.assertEqual(len(self.model_options),1)
        self.assertEqual(self.checkout.last_metrics['validation_error_code'],'invalid_structured_requirement')
        self.assertEqual(self.checkout.last_metrics['validation_step'],'typed_decision')
        self.assertTrue(self.checkout.last_metrics['validation_audit_saved'])
        self.assertEqual(audit.stat().st_mode&0o777,0o600)
        saved=json.loads(audit.read_text())
        self.assertEqual(json.loads(saved['raw_model_output']),choice)
        self.assertNotIn('raw_model_output',self.checkout.last_metrics)

    def test_unsafe_audit_file_cannot_change_validation_or_run_financial_tool(self):
        audit=self.root/'decision-validation-private.jsonl';audit.write_text('preserved');audit.chmod(0o644)
        choice=decision();choice['conditions']=[{'source_span':'결제서 부탁합니다','kind':'manufacturer_expiry','operator':'eq','value':'unknown'}]
        with self.assertRaisesRegex(ValueError,'invalid structured requirement'):
            self.run_choice(choice,validation_audit=audit)
        self.assertEqual(audit.read_text(),'preserved')
        self.assertFalse(self.checkout.last_metrics['validation_audit_saved'])
        self.assertEqual([x['op'] for x in self.calls],['prepare'])

    def test_paraphrased_assent_keeps_verified_product_choice_read_only(self):
        audit=self.root/'decision-validation-private.jsonl'
        choice=decision();choice['assent_span']='결제서 부탁해요'
        choice['conditions']=[{'source_span':'결제서 부탁합니다','kind':'manufacturer_expiry','operator':'eq','value':True}]
        answer,lane=self.run_choice(choice,validation_audit=audit)
        self.assertEqual(answer['data']['payment_request'],{'status':'not_issued'})
        self.assertEqual(lane.last_decision['action'],'hold')
        self.assertEqual(lane.last_decision['item'],choice['item'])
        self.assertEqual(lane.last_decision['conditions'],[{'kind':'manufacturer_expiry','operator':'eq','value':True}])
        self.assertTrue(lane.last_metrics['consent_binding_read_only_hold'])
        self.assertEqual(lane.last_metrics['requested_model_action'],'conditional_quote')
        self.assertEqual([x['op'] for x in self.calls],['prepare','execute'])
        self.assertEqual(self.calls[-1]['decision']['action'],'hold')

    def test_single_character_product_span_is_valid_but_empty_or_unbound_is_not(self):
        d=decision('hold');d['item']=None;d['assent_span']=None;d['target']={'kind':'product','sku':None,'label':'차'}
        parsed,_=typed_decision(json.dumps(d,ensure_ascii=False),'차 재고만 알려주세요',[ROW])
        self.assertEqual(parsed['target']['label'],'차')
        for invalid in ['', '물', '차\n']:
            d['target']['label']=invalid
            with self.assertRaises(ValueError):typed_decision(json.dumps(d,ensure_ascii=False),'차 재고만 알려주세요',[ROW])

    def test_issued_checkout_keeps_extra_model_chosen_inventory_separate_from_payment(self):
        extra=dict(ROW,sku="G00000002",name="합성 차 200g",price_credits=3500,min_price_credits=3000)
        d=decision();d["info_items"].append({k:extra[k] for k in ("sku","grade","price_credits")}|{"relation":"match"})
        original={"reply":"서명된 결제권", "data":{"checkout_jwt":"unchanged-signed-token",
                  "payment_request":{"status":"issued"},"verified_facts":[{"sku":ROW["sku"],"grade":ROW["grade"]}],
                  "condition_report":[{"kind":"current_stock","status":"verified"}],"price":4500}}
        answer,_=self.run_choice(d,rows=[ROW,extra],native_result=original)
        reference=answer["data"]["additional_inventory_information"]
        self.assertFalse(reference["binding"])
        self.assertEqual(reference["source"],"native_prepared_inventory")
        self.assertEqual(reference["items"][0]["sku"],extra["sku"])
        self.assertIn("이번 결제권에는 포함되지 않습니다",answer["reply"])
        for key,value in original["data"].items():self.assertEqual(answer["data"][key],value)
        self.assertEqual([x["op"] for x in self.calls],["prepare","execute"])

    def test_reference_calendar_overflow_cannot_break_an_already_issued_checkout(self):
        extra=dict(ROW,sku="G00000002",name="합성 차",kind="food",food_expiry_verified=True,
                   expires_at=253402300799,price_credits=3500,min_price_credits=3000)
        d=decision();d["info_items"].append({k:extra[k] for k in ("sku","grade","price_credits")}|{"relation":"match"})
        original={"reply":"서명된 결제권","data":{"checkout_jwt":"unchanged-signed-token",
                  "payment_request":{"status":"issued"},"verified_facts":[{"sku":ROW["sku"],"grade":ROW["grade"]}]}}
        answer,_=self.run_choice(d,rows=[ROW,extra],native_result=original)
        self.assertEqual(answer["data"]["checkout_jwt"],original["data"]["checkout_jwt"])
        self.assertIn("합성 차",answer["reply"])

    def test_expired_preparation_cannot_add_reference_information(self):
        from conditional_checkout_host import attach_reference_information
        original={"reply":"서명된 결제권","data":{"payment_request":{"status":"issued"},
                  "checkout_jwt":"unchanged","verified_facts":[{"sku":ROW["sku"]}]}}
        later=deepcopy(original)
        attach_reference_information(later,decision(),{"observed_at":1,"valid_until":2},[ROW],3)
        self.assertEqual(later,original)

    def test_alternative_marker_uses_tool_price_and_requires_the_model_relation(self):
        from decision_wire import expand
        row=dict(ROW,grade="C",price_credits=4010,min_price_credits=3970)
        raw={"a":"quote","i":[0,"alt1"],"show":[[0,"alternative"]],"t":["product","합성 용기"],
             "alt":True,"ok":True,"c":[],"s":"결제서를 주세요"}
        canonical,_=expand(json.dumps(raw,ensure_ascii=False),[row]);native,_=typed_decision(canonical,"합성 용기 결제서를 주세요",[row])
        self.assertEqual(native["item"]["price_credits"],3970)
        self.assertEqual(native["info_items"][0]["price_credits"],4010)
        for bad in [dict(raw,alt=False),dict(raw,show=[[0,"match"]])]:
            with self.assertRaises(ValueError):expand(json.dumps(bad),[row])
        for badrow in [dict(row,grade="B"),dict(row,min_price_credits=4010)]:
            with self.assertRaises(ValueError):expand(json.dumps(raw),[badrow])

    def test_alternative_offer_is_separate_from_mileage_and_keeps_proof_hold(self):
        from conditional_checkout_host import attach_alternative_offers
        row=dict(ROW,grade="C",price_credits=4010,min_price_credits=3970)
        d=decision("hold");d.update(allow_alternatives=True,item=None,info_items=[{k:row[k] for k in ("sku","grade","price_credits")}|{"relation":"alternative"}])
        answer={"reply":"실물 증빙 미확인","data":{"payment_request":{"status":"not_issued"},
            "verified_facts":[{"sku":row["sku"],"grade":"C","public_offer_price_credits":4010,"current_stock":True}],
            "condition_report":[{"kind":"individual_wrap","status":"unknown"}]}}
        attach_alternative_offers(answer,d,{"observed_at":990,"valid_until":1080},[row],1000)
        self.assertEqual(answer["data"]["alternative_offers"][0]["discounted_base_price"],3970)
        self.assertEqual(answer["data"]["payment_request"],{"status":"not_issued"})
        self.assertEqual(answer["data"]["condition_report"][0]["status"],"unknown")
        self.assertIn("마일리지 적립과 별개",answer["reply"])

    def test_compact_reference_expands_to_the_same_validated_native_decision(self):
        from decision_wire import expand
        text="합성 용기 20개 현재 재고가 있으면 결제서를 주세요"
        raw={"a":"quote","i":0,"show":[[0,"match"]],"t":["product","합성 용기"],
             "alt":False,"ok":True,"c":[["현재 재고","stock","eq",True],["20개","count","eq",20]],
             "s":"결제서를 주세요","f":[[0,"count",20,"20개"]]}
        canonical,schema=expand(json.dumps(raw,ensure_ascii=False),[ROW])
        native,_=typed_decision(canonical,text,[ROW])
        self.assertEqual(schema,"compact-v1")
        self.assertEqual(native["item"],REF)
        self.assertEqual(native["info_items"],[dict(REF,relation="match")])
        self.assertEqual(native["conditions"],[{"kind":"current_stock","operator":"eq","value":True},
                                               {"kind":"listing_count","operator":"eq","value":20}])
        self.assertEqual(native["title_facts"],[{"sku":ROW["sku"],"kind":"listing_count","value":20,"evidence":"20개"}])
        self.assertEqual(native["inventory_match"],"unknown")

    def test_bad_compact_reference_never_reaches_the_signer(self):
        raw={"a":"quote","i":0,"show":[[0,"match"]],"t":["product","합성 용기"],
             "alt":False,"ok":True,"c":[],"s":"결제서를 주세요"}
        for changed in [dict(raw,i=-1),dict(raw,i=True),dict(raw,i=1),dict(raw,i=[0,None]),
                        dict(raw,i=[0,1]),dict(raw,ok="true"),
                        dict(raw,f=[[0,"count",20,"없는 제목"]])]:
            with self.subTest(changed=changed):
                self.calls.clear()
                with self.assertRaises((ValueError,TypeError)):
                    self.run_choice(changed,"합성 용기 결제서를 주세요")
                self.assertEqual([x["op"] for x in self.calls],["prepare"])

    def test_unbound_compact_assent_can_only_render_the_model_choice_read_only(self):
        raw={'a':'quote','i':0,'show':[[0,'match']],'t':['exact_sku','G00000001'],
             'alt':False,'ok':True,'c':[],'s':'위조된 허가'}
        answer,lane=self.run_choice(raw)
        self.assertEqual(answer['data']['payment_request'],{'status':'not_issued'})
        self.assertEqual(lane.last_decision['action'],'hold')
        self.assertEqual(self.calls[-1]['decision']['action'],'hold')
        self.assertTrue(lane.last_metrics['consent_binding_read_only_hold'])

    def test_duplicate_compact_json_keys_are_rejected(self):
        from decision_wire import expand
        with self.assertRaises(ValueError):
            expand('{"a":"hold","a":"quote"}',[ROW])

    def test_held_followup_keeps_proof_hold_and_clarifies_public_price_without_reasking_sku(self):
        d=decision("hold")|{"assent_span":None,"target":{"kind":"product","sku":None,"label":"그 상품"}}
        fact={"sku":ROW["sku"],"public_offer_price_credits":4500,"current_stock":True}
        original={"reply":"개별 포장 미확인. 구매를 원하시면 G00000001를 지정해 주세요.",
                  "data":{"reason":"model_hold","payment_request":{"status":"not_issued"},
                          "verified_facts":[fact],"condition_report":[{"kind":"individual_wrap","status":"unknown"}]}}
        answer,_=self.run_choice(d,"그 상품 포장과 가격 확인 부탁해요",target_skus=(ROW["sku"],),native_result=original)
        self.assertEqual(answer["data"],original["data"])
        self.assertNotIn("지정해 주세요",answer["reply"])
        self.assertIn("4,500",answer["reply"])
        self.assertIn("혜택 적용 전",answer["reply"])
        self.assertIn("개별 포장 미확인",answer["reply"])
        self.assertIn("확정된 것은 아닙니다",answer["reply"])

    def test_no_match_reply_distinguishes_partial_scope_from_a_lookup_failure(self):
        class Partial:
            def select(self,text,rows,**kwargs):return rows[:1],{"mode":"indexed_candidates","complete":False}
        d=decision("hold")|{"item":None,"info_items":[],"target":{"kind":"product","sku":None,"label":"합성 용기"},"inventory_match":"unknown","assent_span":None}
        original={"reply":"요청 또는 시장 증빙을 확인하지 못했습니다.","data":{
            "reason":"model_hold","payment_request":{"status":"not_issued"},"verified_facts":[],
            "condition_report":[{"kind":"current_stock","status":"unknown"}]}}
        answer,_=self.run_choice(d,"합성 용기 재고 있나요",rows=[ROW,dict(ROW,sku="G00000002")],native_result=original,candidates=Partial())
        self.assertIn("검색 후보",answer["reply"])
        self.assertNotIn("증빙",answer["reply"])
        self.assertEqual(answer["data"]["condition_report"],original["data"]["condition_report"])
        self.assertFalse(answer["data"]["search_result"]["coverage_complete"])

    def test_full_absence_requires_the_native_full_inventory_witness(self):
        d=decision("hold")|{"item":None,"info_items":[],"target":{"kind":"product","sku":None,"label":"합성 용기"},"inventory_match":"no_candidate","assent_span":None}
        result={"reply":"old","data":{"reason":"model_hold","payment_request":{"status":"not_issued"},
            "inventory_evidence":{"complete":True,"status":"no_candidate"},"verified_facts":[]}}
        answer,_=self.run_choice(d,"합성 용기 재고 있나요",native_result=result)
        self.assertIn("전체 판매 가능 재고",answer["reply"])
        self.assertTrue(answer["data"]["search_result"]["coverage_complete"])

    def test_real_tool_failure_is_never_relabelled_as_absence(self):
        d=decision("hold")|{"item":None,"info_items":[],"target":{"kind":"product","sku":None,"label":"합성 용기"},"assent_span":None}
        result={"reply":"lookup unavailable","data":{"reason":"source_integrity","payment_request":{"status":"not_issued"}}}
        answer,_=self.run_choice(d,"합성 용기 재고 있나요",native_result=result)
        self.assertEqual(answer,result)

    def test_document_prerequisite_is_not_reinterpreted_as_refusal(self):
        self.run_choice(decision())
        sent = self.calls[-1]
        self.assertEqual(sent["decision"]["action"], "conditional_quote")
        self.assertNotIn("text", sent)
        self.assertNotIn("assent_span", sent["decision"])
        self.assertNotIn("commit", sent["broker"])
        signed = deepcopy(sent)
        signature = signed["authority"].pop("signature")
        self.key.public_key().verify(bytes.fromhex(signature), canonical([DOMAIN, signed]))

    def test_model_hold_remains_hold_even_when_text_contains_buy_words(self):
        self.run_choice(decision("hold"))
        self.assertEqual(self.calls[-1]["decision"]["action"], "hold")

    def test_empty_conditions_are_valid_for_a_direct_document_request(self):
        result, _ = typed_decision(json.dumps(decision()), "G00000001 결제서 부탁합니다", [ROW])
        self.assertEqual(result["conditions"], [])

    def test_condition_semantics_and_won_are_not_reparsed(self):
        d = decision()
        d["conditions"] = [{"kind": "price_credits", "operator": "eq", "value": 4500, "source_span": "4,500원"}]
        self.run_choice(d, "G00000001 4,500원에 결제서 부탁합니다.")
        self.assertEqual(self.calls[-1]["decision"]["conditions"], [{"kind":"price_credits","operator":"eq","value":4500}])

    def test_unbound_requirement_is_rejected_before_execution(self):
        for change in ({"conditions": [{"kind":"price_credits","operator":"lte","value":4500,"source_span":"없는 상한"}]},):
            with self.subTest(change=change):
                self.calls.clear()
                with self.assertRaises(ValueError):self.run_choice(decision() | change)
                self.assertEqual([c["op"] for c in self.calls], ["prepare"])

    def test_unknown_sku_grade_or_out_of_bounds_price_is_rejected(self):
        for item in (REF | {"sku":"G00000009"}, REF | {"grade":"A"}, REF | {"price_credits":2999}, REF | {"price_credits":4501}):
            with self.subTest(item=item):
                with self.assertRaises(ValueError):self.run_choice(decision() | {"item":item})

    def test_bounded_negotiated_base_price_is_accepted_without_model_arithmetic(self):
        self.run_choice(decision() | {"item": REF | {"price_credits":4200}})
        self.assertEqual(self.calls[-1]["decision"]["item"]["price_credits"], 4200)

    def test_every_prepared_field_and_row_is_sent_in_order(self):
        for count in (133, 140):
            with self.subTest(count=count):
                food = dict(ROW, sku="F00000002", kind="food", expires_at=1081.5, food_expiry_verified=True,
                            name='가상 떡 "고운 × 20개" / 100g')
                rows = [food, dict(ROW, grade="A"), dict(ROW, price_credits=4600)]
                rows.extend(dict(ROW, sku=f"G{number:08x}") for number in range(3, count - 1))
                rows.append(dict(ROW))
                self.run_choice(decision(), rows=rows, target_skus=(ROW["sku"], food["sku"]))
                payload = self.model_messages[-1][-1]["content"]
                evidence = json.loads(payload)
                self.assertEqual(evidence["row_columns"],
                                 ["sku", "name", "kind", "grade", "price_credits", "min_price_credits",
                                  "expires_at", "food_expiry_verified"])
                self.assertEqual(len(evidence["rows"]), count)
                decoded = [dict(zip(evidence["row_columns"], row, strict=True)) for row in evidence["rows"]]
                self.assertEqual(decoded, rows)
                self.assertEqual(evidence["prior_product_focus"], [food["sku"], ROW["sku"]])
                self.assertEqual(evidence["as_of"], 990)
                self.assertEqual(self.checkout.last_metrics["inventory_rows"], count)
                self.assertEqual(self.checkout.last_metrics["input_json_bytes"], len(payload.encode("utf-8")))

    def test_absent_inventory_stays_empty_and_preserves_requested_sku(self):
        choice = decision("hold") | {"item": None, "info_items": [], "inventory_match": "no_candidate",
                                     "assent_span": None}
        self.run_choice(choice, "G00000001 재고 있나요?", rows=[])
        self.assertEqual(json.loads(self.model_messages[-1][-1]["content"])["rows"], [])
        sent = self.calls[-1]["decision"]
        self.assertEqual(sent["target"], choice["target"])
        self.assertEqual(sent["inventory_match"], "no_candidate")
        self.assertIsNone(sent["item"])

    def test_corrupt_preparation_fails_before_asking_model(self):
        missing_field = {key: value for key, value in ROW.items() if key != "expires_at"}
        for rows, reason in (([ROW, dict(ROW, name="다른 상품")], "duplicate prepared inventory identity"),
                             ([missing_field], "invalid inventory row"),
                             ([dict(ROW, name="가" * 40000)], "decision evidence too large")):
            with self.subTest(reason=reason):
                self.calls.clear()
                with self.assertRaisesRegex(ValueError, reason):
                    self.run_choice(decision(), rows=rows)
                self.assertEqual([call["op"] for call in self.calls], ["prepare"])
                self.assertEqual(self.model_messages, [])

    def test_report_keeps_model_stage_and_elapsed_time_on_timeout(self):
        with self.assertRaises(TimeoutError):
            self.run_choice(TimeoutError())
        self.assertEqual([call["op"] for call in self.calls], ["prepare"])
        self.assertEqual(self.checkout.last_stage, "model")
        self.assertIsNone(self.checkout.last_decision)
        self.assertEqual(self.checkout.last_metrics["inventory_rows"], 1)
        self.assertGreater(self.checkout.last_metrics["input_json_bytes"], 0)
        self.assertGreaterEqual(self.checkout.last_metrics["model_seconds"], 0)

    def test_incomplete_requirements_are_passed_to_native_unchanged(self):
        choice = decision() | {"conditions_complete": False}
        self.run_choice(choice)
        self.assertIs(self.calls[-1]["decision"]["conditions_complete"], False)

    def test_fabricated_public_price_and_title_evidence_are_rejected(self):
        choices = [decision() | {"info_items":[dict(REF,price_credits=4400,relation="match")]},
                   decision() | {"title_facts":[{"sku":ROW["sku"],"kind":"listing_count","value":20,"evidence":"판매자 실물 증빙"}]}]
        for choice in choices:
            with self.assertRaises(ValueError):self.run_choice(choice)

    def test_title_interpretation_is_model_supplied_and_bound_to_source(self):
        row = dict(ROW, name='합성 용기 "100g × 20개" (한정)')
        fact = {"sku":ROW["sku"],"kind":"listing_count","value":20,"evidence":"× 20개"}
        self.run_choice(decision() | {"title_facts":[fact]}, rows=[row])
        self.assertEqual(self.calls[-1]["decision"]["title_facts"], [fact])
        self.calls.clear()
        with self.assertRaisesRegex(ValueError, "unbound title fact"):
            self.run_choice(decision() | {"title_facts": [dict(fact, evidence="x 20개")]}, rows=[row])
        self.assertEqual([call["op"] for call in self.calls], ["prepare"])
        self.assertEqual(self.checkout.last_stage, "decision_validation")

    def test_insufficient_budget_does_not_start_a_doomed_model_call(self):
        with self.assertRaisesRegex(TimeoutError, "insufficient budget"):
            self.run_choice(decision(), timeout=10)
        self.assertEqual([call["op"] for call in self.calls], ["prepare"])
        self.assertEqual(self.model_messages, [])

    def test_thirty_second_decision_retains_verified_execution_time(self):
        # A monotonic clock advances inside the one decision, without sleeping.
        elapsed = [0.0]
        outer = self
        class Model:
            def complete(self, messages, **options):
                outer.assertGreaterEqual(options["timeout"], 30)
                outer.assertLessEqual(options["timeout"], 35)
                elapsed[0] += 30
                return json.dumps(decision())
        def native(args, *, timeout):
            outer.calls.append(deepcopy(args))
            if args["op"] == "prepare":
                elapsed[0] += 2
                return {"status": "prepared", "snapshot": "a"*64, "observed_at": 990,
                        "valid_until": 1080, "rows": [ROW],
                        "payment_request": {"status": "not_issued"}}
            outer.assertGreaterEqual(timeout, 15)
            return {"reply": "unchanged", "data": {"payment_request": {"status": "not_issued"}}}
        lane = ConditionalCheckout(native, clock=lambda: 1000, authority=self.authority)
        with patch("conditional_checkout_host.monotonic", side_effect=lambda: elapsed[0]):
            lane.answer("G00000001 결제서 부탁합니다", Model(), timeout=50, model_timeout=30,
                        public_text="G00000001 결제서 부탁합니다", broker={})
        self.assertEqual(self.calls[-1]["decision"]["action"], "conditional_quote")
        self.assertFalse(lane.last_metrics["execution_budget_hold"])
        self.assertEqual(lane.last_metrics["remaining_before_execution_seconds"], 18)

    def test_model_timeout_always_reserves_signer_budget(self):
        self.run_choice(decision(), timeout=20)
        self.assertLessEqual(self.model_options[-1]["timeout"], 5)
        self.assertGreaterEqual(self.checkout.last_metrics["remaining_before_execution_seconds"], 15)

    def test_disabled_recovery_does_not_disable_normal_decision_authority(self):
        self.run_choice(decision())
        self.assertIn("signature", self.calls[-1]["authority"])

    def test_tampering_any_financial_field_breaks_authority_signature(self):
        self.run_choice(decision())
        sent = deepcopy(self.calls[-1]);signature = sent["authority"].pop("signature")
        sent["decision"]["item"]["price_credits"] = 1
        from cryptography.exceptions import InvalidSignature
        with self.assertRaises(InvalidSignature):
            self.key.public_key().verify(bytes.fromhex(signature), canonical([DOMAIN, sent]))


if __name__ == "__main__":
    unittest.main()

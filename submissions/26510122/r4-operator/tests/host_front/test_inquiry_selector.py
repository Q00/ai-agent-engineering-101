"""Single-provider selection tests with untrusted synthetic model outputs."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/r4_operator_host"))
from decisions import DecisionsClient, DecisionsError, MAX_BYTES
from inquiry_selector import COLUMNS, SingleInquirySelector, SelectionError


TEXT = "두유 2000크레딧 이하와 판매 중인 책상 알려주세요."


def prepared():
    return {
        "status": "ready",
        "snapshot_sha256": "a" * 64,
        "nodes": [{"id": 1, "path": ["음료"], "parent_id": None},
                  {"id": 2, "path": ["가구"], "parent_id": None}],
        "columns": list(COLUMNS),
        "rows": [["G00000001", "B", "두유 1팩", 1, 1400, 2000000000, 3],
                 ["G00000002", "A", "책상", 2, 5000, None, 1]],
        "unknown_attributes": ["ingredients", "warranty"],
        "coverage": {"complete": True, "omitted": 0},
    }


def general_response():
    return {"groups": [
        {"source_span": "두유", "category_id": 1, "status": "candidates",
         "selected": [{"sku": "G00000001", "grade": "B", "price_credits": 1400}],
         "unverified_conditions": [
             {"kind": "price_credits", "source_span": "2000크레딧 이하", "operator": "lte", "value": 2000},
         ]},
        {"source_span": "책상", "category_id": 2, "status": "unverified",
         "selected": [], "unverified_conditions": []},
    ]}


class General:
    def __init__(self, response=None):
        self.calls = []
        self.response = general_response() if response is None else response

    def complete(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        return json.dumps(self.response)


class Decisions:
    def __init__(self):
        self.calls = []

    def evaluate(self, evidence, questions, *, api_key, timeout):
        self.calls.append((evidence, questions, api_key, timeout))
        return {"category_0": 0.98, "category_1": 0.80,
                "candidate_0": 0.91, "candidate_1": None, "fit_0": "acceptable", "fit_1": "unknown"}


class InquirySelectorTests(unittest.TestCase):
    def test_absent_product_intent_survives_no_matching_owned_category_in_same_batch(self):
        class AbsentProduct:
            def __init__(self): self.calls = 0
            def evaluate(self, evidence, questions, **kwargs):
                self.calls += 1
                return {q["name"]: (.99 if q["name"] == "product_inquiry" else
                                    "contradicted" if q["type"] == "choice" else 0.0) for q in questions}
        service = AbsentProduct()
        result = SingleInquirySelector(decisions=service).select("합성 운동화 있나요?", prepared(), timeout=3, api_key="synthetic")
        self.assertEqual(result["groups"], [])
        self.assertTrue(result["product_inquiry"])
        self.assertEqual(service.calls, 1)

    def test_unverified_intent_or_greeting_cannot_authorize_recovery(self):
        for confidence in (None, 0, .8, .949):
            class Greeting:
                def evaluate(self, evidence, questions, **kwargs):
                    return {q["name"]: (confidence if q["name"] == "product_inquiry" else
                                        "contradicted" if q["type"] == "choice" else 0.0) for q in questions}
            result = SingleInquirySelector(decisions=Greeting()).select("안녕하세요", prepared(), timeout=3, api_key="synthetic")
            self.assertFalse(result["product_inquiry"])

    def test_general_model_one_call_all_public_rows_and_unknowns(self):
        model = General()
        original = prepared()
        result = SingleInquirySelector(model=model).select(TEXT, original, timeout=7)
        self.assertEqual(len(model.calls), 1)
        messages, options = model.calls[0]
        captured = json.loads(messages[1]["content"])
        self.assertEqual(captured["rows"], original["rows"])
        self.assertEqual(captured["unknown_attributes"], original["unknown_attributes"])
        self.assertEqual(options, {"timeout": 7, "max_tokens": 1200})
        self.assertEqual(len(result["groups"]), 2)
        self.assertEqual(result["groups"][0]["unverified_conditions"][0]["value"], 2000)
        self.assertEqual(result["groups"][1]["status"], "unverified")
        self.assertEqual(result["snapshot_sha256"], "a"*64)
        self.assertFalse(result["coverage_complete"])

    def test_invented_fact_or_condition_rejected_without_retry(self):
        for field, value in (("sku", "GFFFFFFFF"), ("grade", "C"), ("price_credits", 1399)):
            response = general_response()
            response["groups"][0]["selected"][0][field] = value
            model = General(response)
            with self.subTest(field=field), self.assertRaisesRegex(SelectionError, "invalid_selection"):
                SingleInquirySelector(model=model).select(TEXT, prepared(), timeout=3)
            self.assertEqual(len(model.calls), 1)
        response = general_response()
        response["groups"][0]["unverified_conditions"][0]["source_span"] = "원문에 없는 조건"
        with self.assertRaisesRegex(SelectionError, "invalid_selection"):
            SingleInquirySelector(model=General(response)).select(TEXT, prepared(), timeout=3)

    def test_decisions_batches_groups_and_candidates_without_claiming_conditions(self):
        service = Decisions()
        result = SingleInquirySelector(decisions=service).select(TEXT, prepared(), timeout=2, api_key="fixture-only")
        self.assertEqual(len(service.calls), 1)
        _, questions, _, _ = service.calls[0]
        self.assertEqual(len(questions), 7)
        self.assertEqual([q["type"] for q in questions], ["predicate"] * 5 + ["choice"] * 2)
        self.assertEqual([g["status"] for g in result["groups"]], ["candidates", "unverified"])
        self.assertEqual([g["unverified_conditions"] for g in result["groups"]], [None, None])
        self.assertFalse(result["coverage_complete"])

    def test_readonly_sku_lookup_separates_checkout_refusal_from_product_exclusion(self):
        class FixtureDecisions(Decisions):
            def __init__(self, excluded):
                super().__init__()
                self.excluded = excluded

            def evaluate(self, evidence, questions, **kwargs):
                scores = super().evaluate(evidence, questions, **kwargs)
                return scores | {
                    "category_0": 0.03 if self.excluded else 0.98,
                    "category_1": 0.01,
                    "candidate_0": 0.03 if self.excluded else 0.99,
                    "fit_0": "contradicted" if self.excluded else "acceptable",
                }

        for excluded, request in (
            (False, "G00000001의 가격과 등급만 알려주세요."),
            (True, "G00000001 상품 자체는 빼고 안내해 주세요."),
        ):
            text = "점검용입니다. " + request + " 구매하지 않으며 결제서는 발급하지 마세요."
            with self.subTest(excluded=excluded):
                service = FixtureDecisions(excluded)
                result = SingleInquirySelector(decisions=service).select(text, prepared(), timeout=3)
                self.assertEqual(len(service.calls), 1)
                evidence, questions, _, _ = service.calls[0]
                self.assertIn(text, evidence.values())
                instructions = {q["name"]: q["instructions"] for q in questions}
                self.assertIn("requested for purchase or information", instructions["category_0"])
                self.assertIn("requested SKU information lookup", instructions["candidate_0"])
                self.assertIn("does not affect fit", instructions["fit_0"])
                self.assertIn("product exclusion is a conflict", instructions["fit_0"])
                selected = [item for group in result["groups"] for item in group["selected"]]
                self.assertEqual(selected, [] if excluded else [
                    {"sku": "G00000001", "grade": "B", "price_credits": 1400},
                ])
                self.assertFalse(result["coverage_complete"])

    def test_missing_second_group_never_claims_complete(self):
        partial = general_response()
        partial["groups"].pop()
        result = SingleInquirySelector(model=General(partial)).select(TEXT, prepared(), timeout=3)
        self.assertFalse(result["coverage_complete"])

    def test_full_inventory_evidence_keeps_142_rows_in_one_call(self):
        catalogue = prepared()
        representative = catalogue["rows"][0]
        catalogue["rows"] += [[f"G{index:08x}", *representative[1:]] for index in range(3, 143)]
        model = General()
        SingleInquirySelector(model=model).select(TEXT, catalogue, timeout=3)
        messages, _ = model.calls[0]
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(json.loads(messages[1]["content"])["rows"], catalogue["rows"])
        self.assertEqual(len(catalogue["rows"]), 142)

    def test_decisions_drops_known_conflict_but_retains_unknown_reference(self):
        class ConflictAndUnknown:
            calls = 0
            def evaluate(self, evidence, questions, **kwargs):
                self.calls += 1
                return {"category_0": 0.99, "category_1": 0.99,
                        "candidate_0": 0.999, "candidate_1": 0.94,
                        "fit_0": "contradicted", "fit_1": "unknown"}
        service = ConflictAndUnknown()
        answer = SingleInquirySelector(decisions=service).select(TEXT, prepared(), timeout=3)
        self.assertEqual(service.calls, 1)
        self.assertEqual(answer["groups"][0]["selected"], [])
        self.assertEqual(answer["groups"][0]["status"], "unverified")
        self.assertEqual(answer["groups"][1]["selected"][0]["sku"], "G00000002")
        self.assertIsNone(answer["groups"][1]["unverified_conditions"])
        self.assertFalse(answer["coverage_complete"])

    def test_no_row_prefixes_do_not_take_group_slots(self):
        catalogue = prepared()
        catalogue["nodes"].insert(0, {"id": 3, "parent_id": None, "path": ["상품"]})
        catalogue["nodes"][1]["parent_id"] = 3
        catalogue["nodes"][2]["parent_id"] = 3
        class DecisionsWithAncestor:
            def evaluate(self, evidence, questions, **kwargs):
                self.ids = {item["name"] for item in questions}
                self.node_ids = [node["id"] for node in evidence["categories"].values()]
                return {item["name"]: 0.9 if item["type"]=="predicate" else "acceptable" for item in questions}
        service = DecisionsWithAncestor()
        result = SingleInquirySelector(decisions=service).select(TEXT, catalogue, timeout=3)
        self.assertEqual(service.node_ids, [3, 1, 2])
        self.assertNotIn("category_0", service.ids)
        self.assertEqual([g["category_id"] for g in result["groups"]], [1, 2])

    def test_decisions_batch_over_budget_reports_failure_before_inference(self):
        catalogue = prepared()
        row = catalogue["rows"][0]
        catalogue["rows"] += [[f"G{index:08x}", *row[1:]] for index in range(3, 201)]
        service = Decisions()
        with self.assertRaisesRegex(RuntimeError, "^question_budget_exceeded$"):
            SingleInquirySelector(decisions=service).select(TEXT, catalogue, timeout=3)
        self.assertEqual(service.calls, [])

    def test_decisions_identifies_each_of_142_rows_by_stable_key(self):
        catalogue = prepared()
        row = catalogue["rows"][0]
        catalogue["rows"] += [[f"G{index:08x}", *row[1:]] for index in range(3, 143)]
        class Capture:
            calls = 0
            def evaluate(self, evidence, questions, **kwargs):
                self.calls += 1
                self.evidence, self.questions = evidence, questions
                return {item["name"]: 0.9 if item["type"] == "predicate" else "unknown" for item in questions}
        service = Capture()
        SingleInquirySelector(decisions=service).select(TEXT, catalogue, timeout=3)
        self.assertEqual(service.calls, 1)
        self.assertEqual(len(service.questions), 287)
        products = service.evidence["products"]
        self.assertEqual(len(products), 142)
        questions = {q["name"]: q["instructions"] for q in service.questions}
        for index, row in enumerate(catalogue["rows"]):
            key = f"{row[0]}|{row[1]}|{row[4]}"
            self.assertEqual(products[key], dict(zip(COLUMNS, row)))
            self.assertIn(repr(key), questions[f"candidate_{index}"])
            self.assertIn(repr(key), questions[f"fit_{index}"])
        self.assertIn(repr("2"), questions["category_1"])
        self.assertNotIn("rows", service.evidence)

    def test_full_inventory_decisions_request_fits_transport_budget(self):
        catalogue = prepared()
        catalogue["nodes"] = [
            {"id": index, "path": ["생활 및 식품", f"카테고리 {index}"], "parent_id": None}
            for index in range(1, 51)
        ]
        catalogue["rows"] = [
            [f"G{index:08x}", "B", f"[공개 상품] 국내산 아침식사에 어울리는 제품 190 mL × 24팩 {index}",
             1 + index % 50, 1400, 2000000000, 3]
            for index in range(142)
        ]

        class Capture(DecisionsClient):
            def _bounded_response(self, request, timeout):
                self.payload = request.data
                raise DecisionsError("fixture_no_network")

        service = Capture()
        with self.assertRaisesRegex(DecisionsError, "fixture_no_network"):
            SingleInquirySelector(decisions=service).select(TEXT, catalogue, timeout=3, api_key="fixture-only")
        payload = json.loads(service.payload)
        self.assertLessEqual(len(service.payload), MAX_BYTES)
        self.assertEqual(len(payload["input"][0]["content"][0]["data"]["products"]), 142)
        self.assertEqual(len(payload["questions"]), 335)

    def test_timeout_is_not_retried_or_replaced(self):
        hits = []
        class TimedOut:
            def complete(self, messages, **options):
                hits.append(options)
                raise TimeoutError("private provider detail")
        with self.assertRaisesRegex(SelectionError, "^timeout$"):
            SingleInquirySelector(model=TimedOut()).select(TEXT, prepared(), timeout=3)
        self.assertEqual(hits, [{"timeout": 3, "max_tokens": 1200}])

    def test_one_provider_only_and_invalid_prepared_no_request(self):
        with self.assertRaises(ValueError):
            SingleInquirySelector(model=General(), decisions=Decisions())
        model = General()
        malformed = prepared()
        malformed["rows"][0][4] = True
        with self.assertRaisesRegex(SelectionError, "invalid_prepared_catalogue"):
            SingleInquirySelector(model=model).select(TEXT, malformed, timeout=3)
        self.assertEqual(model.calls, [])


if __name__ == "__main__":
    unittest.main()

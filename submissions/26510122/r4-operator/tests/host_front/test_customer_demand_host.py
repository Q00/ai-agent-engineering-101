"""Offline exact-time demand collection tests with no durable raw inquiry or finance."""
import fcntl
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/r4_operator_host"))

from customer_demand_host import collect_once, event_ref, question_hash

NOW = 2_000_000_000
TEXT = "강아지 사료 또는 배변 패드 중 하나면 결제서를 부탁해요. 예산 3만원입니다."


def dataset(entries, known=()):
    customers = {}
    groups = {}
    for ref, at, complete, result_kind in entries:
        customer = {"at": at, "role": "customer", "payload": {"text": TEXT, "from": "operator"}}
        customers[ref] = customer
        rows = [customer]
        if complete:
            if result_kind == "held":
                rows.append({"role": "tool", "payload": {"validation": "verified_checkout_hold"}})
            elif result_kind in ("no_match", "offered"):
                rows.append({"role": "tool", "payload": {"validation": "verified_public_renderer",
                              "selected_count": 0 if result_kind == "no_match" else 1}})
            data = {"checkout_jwt": "[customer-only]"} if result_kind == "checkout" else {}
            rows.append({"at": at + 1, "role": "customer_received",
                         "payload": {"state": "input_required", "reply": "fixture", "data": data}})
        groups[ref] = rows
    return [], groups, customers, set(known), {}


class Model:
    def __init__(self, *, outcome=None):
        self.calls = []
        self.outcome = outcome

    def complete(self, messages, **options):
        data = json.loads(messages[1]["content"])
        self.calls.append((data, options))
        if self.outcome == "timeout":
            raise TimeoutError("synthetic private error " + TEXT)
        response = {"events": [
            {"event_ref": row["event_ref"], "interpretation": {
                "groups": [{"relation": "any_of", "items": [
                    {"product_phrase": "강아지 사료", "canonical": "강아지 사료", "queries": ["강아지 사료"]},
                    {"product_phrase": "배변 패드", "canonical": "배변 패드", "queries": ["배변 패드"]},
                ]}],
                "constraints": [{"kind": "price_max", "source_span": "3만원", "value": "3만원"}],
                "intent": "conditional_purchase",
            }} for row in data["events"]
        ]}
        if self.outcome == "split":
            response["events"][0]["interpretation"]["groups"][0]["items"][0]["queries"] = ["강아지", "사료"]
        if self.outcome == "invalid":
            response["events"][0]["interpretation"]["constraints"][0]["value"] = 30000
        return json.dumps(response)


class Recorder:
    def __init__(self, *, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, args):
        self.calls.append(args)
        if args["op"] == "exclude":
            return {"status": "excluded"}
        return {"status": "storage_unavailable" if self.fail else "recorded"}


class CollectorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name) / "collector"
        self.now = NOW

    def run_cycle(self, reader, model, recorder):
        return collect_once(Path("/synthetic/operator"), self.directory,
                            reader=reader, model=model, recorder=recorder, clock=lambda: self.now)

    def test_completed_non_probe_only_and_no_customer_data_at_rest(self):
        rows = [
            ("observed-ref", NOW - 200, True, "no_match"),
            ("synthetic-probe-ref", NOW - 260, True, "offered"),
            ("still-open-ref", NOW - 200, False, None),
            ("within-grace-ref", NOW - 120, True, "no_match"),
            ("older-than-window", NOW - 86_401, True, "no_match"),
        ]
        reader = lambda op: dataset(rows, {"synthetic-probe-ref"})
        model, native = Model(), Recorder()
        answer = self.run_cycle(reader, model, native)
        self.assertEqual(answer["status"], "ok")
        self.assertEqual(answer["record_statuses"], {"recorded": 1})
        self.assertEqual(model.calls[0][1], {"timeout": 20, "max_tokens": 2000})
        self.assertEqual(len(model.calls), 1)
        exclude, record = native.calls
        self.assertEqual(exclude["event_refs"], [event_ref("synthetic-probe-ref")])
        self.assertEqual(record["event_ref"], event_ref("observed-ref"))
        self.assertEqual(record["source_text"], TEXT)
        self.assertEqual(record["outcome"], "no_match")
        self.assertEqual(record["question_hash"], question_hash(TEXT))
        self.assertEqual(record["interpretation"]["groups"][0]["relation"], "any_of")
        self.assertEqual(len(record["interpretation"]["groups"][0]["items"]), 2)
        paths = [path for path in self.directory.iterdir() if path.suffix == ".json"]
        self.assertEqual(len(paths), 2)
        for path in paths:
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(TEXT, path.read_text())
            self.assertNotIn("observed-ref", path.read_text())
        again = self.run_cycle(reader, Model(), Recorder())
        self.assertEqual(again["model_calls"], 0)

    def test_masks_source_before_model_recorder_and_question_hash(self):
        private = [
            ".".join(["J"*16,"K"*17,"L"*18]), "0x"+"1"*64, "0x"+"2"*40,
            "R"*43, "fixture.mail@example.invalid", "010-1234-5678",
        ]
        source = TEXT + " 지갑·권리·송금·연락: " + " ".join(private)
        events = dataset([("request", NOW - 300, True, "no_match")])
        events[2]["request"]["payload"]["text"] = source
        model, native = Model(), Recorder()
        result = self.run_cycle(lambda _: events, model, native)
        self.assertEqual(result["record_statuses"], {"recorded": 1})
        sent = model.calls[0][0]["events"][0]["source_text"]
        self.assertEqual(native.calls[0]["source_text"], sent)
        self.assertEqual(native.calls[0]["question_hash"], question_hash(sent))
        self.assertNotEqual(native.calls[0]["question_hash"], question_hash(source))
        for value in private:
            self.assertNotIn(value, json.dumps(model.calls))
            self.assertNotIn(value, json.dumps(native.calls))
        self.assertIn("강아지 사료", sent)
        self.assertIn("배변 패드", sent)
        constraint = native.calls[0]["interpretation"]["constraints"][0]
        self.assertEqual((constraint["source_span"], constraint["value"]), ("3만원","3만원"))
        self.assertIn(constraint["source_span"], sent)

    def test_late_probe_filtered_before_record_then_sync_on_later_cycle(self):
        rows = [("late-probe", NOW - 400, True, "held"), ("actual", NOW - 375, True, "offered")]
        reads = iter([dataset(rows), dataset(rows, {"late-probe"})])
        native = Recorder()
        summary = self.run_cycle(lambda _: next(reads), Model(), native)
        self.assertEqual(summary["record_statuses"], {"excluded": 1, "recorded": 1})
        self.assertEqual([call["op"] for call in native.calls], ["exclude", "record"])
        self.assertEqual(native.calls[1]["outcome"], "offered")
        third = Recorder()
        self.run_cycle(lambda _: dataset(rows, {"late-probe", "actual"}), Model(), third)
        self.assertEqual(set(third.calls[0]["event_refs"]), {event_ref("late-probe"), event_ref("actual")})
        self.assertTrue(all(call["op"] == "exclude" for call in third.calls))

    def test_single_hangul_products_are_supported_without_relaxing_source_binding(self):
        from customer_demand_host import _interpretation
        for word in ("펜", "쌀", "빵"):
            v={"intent":"inquiry","constraints":[],"groups":[{"relation":"all_of","items":[
               {"product_phrase":word,"canonical":word,"queries":[word]}]}]}
            self.assertEqual(_interpretation(v,word+" 있나요"),v)
        for word in ("a","1"):
            v["groups"][0]["items"][0]={"product_phrase":word,"canonical":word,"queries":[word]}
            with self.assertRaises(ValueError):_interpretation(v,word+" 있나요")

    def test_invalid_interpretation_does_not_block_valid_neighbour(self):
        reader=lambda _:dataset([("bad",NOW-400,True,"held"),("good",NOW-399,True,"held")])
        native=Recorder()
        out=self.run_cycle(reader,Model(outcome="invalid"),native)
        self.assertEqual(out["record_statuses"],{"interpretation_rejected":1,"recorded":1})
        self.assertEqual([r["event_ref"] for r in native.calls],[event_ref("good")])
        self.assertNotIn(event_ref("bad"),json.loads((self.directory/"checkpoint.json").read_text()))

    def test_ignored_product_record_is_not_silently_marked_processed(self):
        reader=lambda _:dataset([("missing",NOW-200,True,"held")])
        out=self.run_cycle(reader,Model(),lambda args:{"status":"ignored"})
        self.assertEqual(out["status"],"classification_pending")
        self.assertNotIn(event_ref("missing"),json.loads((self.directory/"checkpoint.json").read_text()))

    def test_unclassified_and_native_failures_are_retryable(self):
        reader = lambda _: dataset([("one", NOW - 200, True, "held")])
        for outcome in ("timeout", "invalid", "split"):
            native = Recorder()
            result = self.run_cycle(reader, Model(outcome=outcome), native)
            self.assertEqual(result["status"], "pending_error" if outcome == "timeout" else "classification_pending")
            self.assertEqual(native.calls, [])
            self.assertNotIn(TEXT, json.dumps(result))
            self.now += 300
        first = self.run_cycle(reader, Model(), Recorder(fail=True))
        self.assertEqual(first["status"], "classification_pending")
        self.now += 300
        second = Recorder()
        result = self.run_cycle(reader, Model(), second)
        self.assertEqual(result["record_statuses"], {"recorded": 1})
        self.assertEqual(second.calls[0]["outcome"], "held")

    def test_bad_oldest_batch_defers_and_later_demand_progresses(self):
        reader = lambda _: dataset([(str(i), NOW - 400 + i, True, "held") for i in range(3)])
        native = Recorder()
        bad = self.run_cycle(reader, Model(outcome="timeout"), native)
        self.assertEqual((bad["pending_in_bounded_window"], bad["deferred"]), (3, 2))
        self.assertEqual(native.calls, [])
        good = self.run_cycle(reader, Model(), native)
        self.assertEqual((good["model_calls"], good["deferred"]), (1, 2))
        self.assertEqual([call["event_ref"] for call in native.calls], [event_ref("2")])
        retry = self.directory / "retry-after.json"
        self.assertEqual(json.loads(retry.read_bytes()), {event_ref(str(i)): NOW+300 for i in range(2)})
        self.assertEqual(retry.stat().st_mode & 0o777, 0o600)

    def test_only_native_failure_cools_down_and_retries_on_expiry(self):
        reader = lambda _: dataset([(str(i), NOW - 400 + i, True, "held") for i in range(2)])
        failed = event_ref("0")
        recorder = Recorder()
        def unreliable(args):
            if args.get("event_ref") == failed:
                raise RuntimeError("private raw native error")
            return recorder(args)
        result = self.run_cycle(reader, Model(), unreliable)
        self.assertEqual(result["record_statuses"], {"pending":1,"recorded":1})
        self.assertEqual(result["deferred"], 1)
        self.assertEqual(self.run_cycle(reader, Model(), recorder)["model_calls"], 0)
        self.now += 299
        self.assertEqual(self.run_cycle(reader, Model(), recorder)["model_calls"], 0)
        self.now += 1
        self.assertEqual(self.run_cycle(reader, Model(), recorder)["record_statuses"], {"recorded":1})
        self.assertEqual([call["event_ref"] for call in recorder.calls], [event_ref("1"), failed])

    def test_oldest_first_bounded_backlog_and_one_batch_model(self):
        rows = [(f"ref-{i}", NOW - 1000 + i, True, "offered") for i in range(215)]
        reader = lambda _: dataset(rows)
        model, native = Model(), Recorder()
        result = self.run_cycle(reader, model, native)
        self.assertEqual(result["pending_in_bounded_window"], 200)
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(len(native.calls), 2)
        self.assertEqual([call["event_ref"] for call in native.calls], [event_ref(f"ref-{i}") for i in range(2)])
        self.assertEqual(len({call["question_hash"] for call in native.calls}), 1)
        self.assertEqual(len({call["event_ref"] for call in native.calls}), 2)
        self.assertEqual(question_hash("Ａ  B"), question_hash("a b"))

    def test_unavailable_verification_is_never_a_verified_no_match(self):
        events = dataset([("one", NOW - 200, True, "held")])
        events[1]["one"][1]["payload"]["validation"] = "public_verification_unavailable"
        native = Recorder()
        self.run_cycle(lambda _: events, Model(), native)
        self.assertEqual(native.calls[0]["outcome"], "held")

    def test_second_cycle_never_starts_while_lock_is_owned(self):
        self.directory.mkdir(mode=0o700)
        path = self.directory / "collector.lock"
        with path.open("xb") as locked:
            path.chmod(0o600)
            fcntl.flock(locked, fcntl.LOCK_EX | fcntl.LOCK_NB)
            def no_read(_):
                self.fail("busy collector must not read inquiry source")
            result = self.run_cycle(no_read, Model(), Recorder())
        self.assertEqual(result, {"status": "busy", "model_calls": 0})

    def test_checkout_label_requires_observed_final_evidence(self):
        reader = lambda _: dataset([("real-checkout", NOW - 300, True, "checkout")])
        native = Recorder()
        self.run_cycle(reader, Model(), native)
        self.assertEqual(native.calls[0]["outcome"], "checkout")
        self.assertNotIn("checkout_jwt", json.dumps(native.calls))


if __name__ == "__main__":
    unittest.main()

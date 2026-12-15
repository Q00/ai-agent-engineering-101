"""Synthetic HTTP transport tests. No API keys or network calls."""
import io
import json
from pathlib import Path
import sys
from threading import Event
from time import monotonic
import unittest
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/r4_operator_host"))

from decisions import DecisionsClient, DecisionsError, InquiryDecisions, NoRedirect


class DecisionsTests(unittest.TestCase):
    def test_typed_results_map_by_name_and_preserve_refusal(self):
        def fake(request, *, timeout):
            self.assertEqual(request.full_url, "https://api.openai.com/v1/decisions")
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(request.get_header("Authorization"), "Bearer fixture-auth")
            self.assertEqual(timeout, 3)
            body = json.loads(request.data)
            self.assertEqual(body["model"], "gpt-6-luna")
            self.assertEqual(body["input"][0]["content"][0], {"type": "input_json", "data": {"test": True}})
            return io.BytesIO(json.dumps({"answers": [
                {"type": "refusal", "name": "unresolved"},
                {"type": "score", "name": "strength", "score": 0.6},
                {"type": "choice", "name": "label", "choice": "cat"},
                {"type": "predicate", "name": "known", "probability": 0.0},
            ]}).encode())

        result = DecisionsClient(opener=fake).evaluate({"test": True}, [
            {"name": "known", "type": "predicate", "instructions": "Known?"},
            {"name": "label", "type": "choice", "instructions": "Which label?",
             "choices": [{"value": "cat"}, {"value": "dog"}]},
            {"name": "strength", "type": "score", "instructions": "How strong?",
             "levels": [{"label": "weak"}, {"label": "strong"}]},
            {"name": "unresolved", "type": "predicate", "instructions": "Confirmed?"},
        ], api_key="fixture-auth", timeout=3)
        self.assertEqual(result, {"known": 0.0, "label": "cat", "strength": 0.6, "unresolved": None})

    def test_response_contract_and_size_fail_closed(self):
        for response, code in [
            (b'{"answers":[]}', "invalid_response"),
            (b'{"answers":[{"name":"p","type":"predicate","probability":true}]}', "invalid_response"),
            (b'{"answers":[{"name":"p","type":"predicate","probability":NaN}]}', "invalid_response"),
            (b'{"answers":[{"name":"p","type":"choice","choice":"x"}]}', "invalid_response"),
            (b'{"answers":[{"name":"unknown","type":"predicate","probability":1}]}', "invalid_response"),
            (b'not JSON', "invalid_response"),
            (b' '*262145, "response_too_large"),
        ]:
            with self.subTest(code=code):
                client = DecisionsClient(opener=lambda *args, **kwargs: io.BytesIO(response))
                with self.assertRaisesRegex(DecisionsError, f"^{code}$"):
                    client.evaluate("x", [{"name": "p", "type": "predicate", "instructions": "Test"}],
                                    api_key="fixture-auth", timeout=2)

    def test_transport_errors_are_sanitized_and_never_retried(self):
        for error, expected in [
            (TimeoutError("private detail"), ("timeout", None)),
            (URLError(TimeoutError("private detail")), ("timeout", None)),
            (URLError("private detail"), ("transport_error", None)),
            (HTTPError("https://api.openai.com/v1/decisions", 401, "private detail", {},
                       io.BytesIO(b"private body")), ("http_error", 401)),
        ]:
            hits = []
            def fake(request, *, timeout):
                hits.append(timeout)
                raise error
            with self.subTest(expected=expected), self.assertRaises(DecisionsError) as failure:
                DecisionsClient(opener=fake).evaluate("private evidence", [
                    {"name": "p", "type": "predicate", "instructions": "Test"},
                ], api_key="fixture-auth", timeout=1.25)
            self.assertEqual(hits, [1.25])
            self.assertEqual((failure.exception.code, failure.exception.status), expected)
            self.assertNotIn("private", str(failure.exception))
            self.assertTrue(failure.exception.__suppress_context__)

    def test_overall_deadline_does_not_wait_for_a_slow_response_read(self):
        release, reading, closed = Event(), Event(), Event()

        class SlowBody(io.BytesIO):
            def read1(self, limit):
                reading.set()
                release.wait(3)
                return b""

            def __exit__(self, *args):
                closed.set()
                super().__exit__(*args)

        client = DecisionsClient(opener=lambda *args, **kwargs: SlowBody())
        start = monotonic()
        try:
            with self.assertRaisesRegex(DecisionsError, "^timeout$"):
                client.evaluate("synthetic", [
                    {"name": "p", "type": "predicate", "instructions": "Test"},
                ], api_key="fixture-auth", timeout=0.25)
            self.assertTrue(reading.is_set())
            self.assertLess(monotonic() - start, 1.5)
        finally:
            release.set()
        self.assertTrue(closed.wait(2))

    def test_invalid_request_never_connects(self):
        def forbidden(*args, **kwargs):
            self.fail("invalid request was submitted")
        client = DecisionsClient(opener=forbidden)
        question = {"name": "p", "type": "predicate", "instructions": "Test"}
        for questions, key, timeout in [
            ([question], "unsafe"+chr(10)+"header", 1),
            ([question], "fixture-auth", float("nan")),
            ([question, question], "fixture-auth", 1),
            ([{"name": "p", "type": "choice", "instructions": "Test", "choices": []}], "fixture-auth", 1),
        ]:
            with self.subTest(), self.assertRaises(DecisionsError):
                client.evaluate("x", questions, api_key=key, timeout=timeout)
        self.assertIsNone(NoRedirect().redirect_request(None, None, 307, None, None, "https://fixture.invalid"))

    def test_inquiry_batches_category_and_candidate_decisions(self):
        batches = []
        def fake(request, *, timeout):
            body = json.loads(request.data)
            batches.append(body)
            replies = []
            for q in body["questions"]:
                result = {"choice": "category_1"} if q["type"] == "choice" else {"probability": 0.8}
                replies.append({"type": q["type"], "name": q["name"], **result})
            return io.BytesIO(json.dumps({"answers": replies}).encode())
        classifier = InquiryDecisions(DecisionsClient(opener=fake))
        response = classifier.classify("두유와 책상 알려주세요", {"drink": "음료", "furniture": "가구"},
                                       api_key="fixture-auth", timeout=2)
        self.assertEqual(response["category_probabilities"], {"drink": 0.8, "furniture": 0.8})
        self.assertEqual(response["primary_category"], "furniture")
        self.assertEqual(response["intents"]["checkout_document"], 0.8)
        self.assertEqual(len(batches), 1)
        scored = classifier.evaluate_candidates("두유와 책상 알려주세요", [
            {"name": "두유", "preferred_price": 10, "internal_order_ref": "never transmit"},
            {"name": "책상", "grade": "A"},
        ], api_key="fixture-auth", timeout=2)
        self.assertEqual(scored, {0: 0.8, 1: 0.8})
        self.assertEqual(len(batches), 2)
        self.assertNotIn("never transmit", json.dumps(batches[1]))


if __name__ == "__main__":
    unittest.main()

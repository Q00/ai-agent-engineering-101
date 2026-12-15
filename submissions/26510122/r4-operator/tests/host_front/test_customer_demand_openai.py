"""Mocked Responses transport. No provider, keys, or network used."""
import io
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/r4_operator_host"))

from customer_demand_openai import OpenAIDemand, DemandResponseError, SCHEMA
from decisions import DecisionsClient, DecisionsError

MESSAGES = [{"role": "system", "content": "synthetic schema"}]


def envelope(part, status="completed"):
    return {"status": status, "output": [
        {"type": "reasoning"}, {"type": "message", "role": "assistant", "content": [part]},
    ]}


class ResponsesTests(unittest.TestCase):
    def call(self, value):
        calls = []
        def fake(request, *, timeout):
            calls.append((request, timeout))
            return io.BytesIO(value if isinstance(value, bytes) else json.dumps(value).encode())
        model = OpenAIDemand("fixture-key", "gpt-6-luna", transport=DecisionsClient(opener=fake))
        return model, calls

    def test_strict_store_false_no_tools_one_request(self):
        output = '{"events":[]}'
        model, calls = self.call(envelope({"type": "output_text", "text": output}))
        self.assertEqual(model.complete(MESSAGES, timeout=20, max_tokens=2000), output)
        self.assertEqual(len(calls), 1)
        request, timeout = calls[0]
        self.assertEqual(timeout, 20)
        self.assertEqual(request.full_url, "https://api.openai.com/v1/responses")
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer fixture-key")
        body = json.loads(request.data)
        self.assertEqual(body["input"], MESSAGES)
        self.assertIs(body["store"], False)
        self.assertEqual(body["max_output_tokens"], 2000)
        self.assertNotIn("tools", body)
        description = body["text"]["format"]
        self.assertEqual((description["type"], description["strict"], description["schema"]),
                         ("json_schema", True, SCHEMA))
        self.assertNotIn("fixture-key", json.dumps(body))

    def test_invalid_outer_or_structured_json(self):
        for response, message in (
            (b"raw private malformed body", "invalid_response"),
            (envelope({"type": "output_text", "text": "private invalid JSON"}), "invalid_structured_output"),
            (envelope({"type": "output_text", "text": "[]"}), "invalid_structured_output"),
        ):
            model, calls = self.call(response)
            with self.subTest(message=message), self.assertRaisesRegex(DemandResponseError, f"^{message}$"):
                model.complete(MESSAGES, timeout=20, max_tokens=2000)
            self.assertEqual(len(calls), 1)

    def test_refusal_and_incomplete_do_not_fallback(self):
        for response, error in (
            (envelope({"type": "refusal", "refusal": "private fixture"}), "refusal_or_invalid_response"),
            (envelope({"type": "output_text", "text": "{}"}, status="incomplete"), "incomplete_response"),
        ):
            model, calls = self.call(response)
            with self.subTest(error=error), self.assertRaisesRegex(DemandResponseError, f"^{error}$"):
                model.complete(MESSAGES, timeout=20, max_tokens=2000)
            self.assertEqual(len(calls), 1)

    def test_transport_error_sanitized_and_not_retried(self):
        hits = []
        def opener(request, *, timeout):
            hits.append(timeout)
            raise TimeoutError("private fixture")
        model = OpenAIDemand("fixture-key", "gpt-4.1-mini-2025-04-14", transport=DecisionsClient(opener=opener))
        with self.assertRaisesRegex(DecisionsError, "^timeout$"):
            model.complete(MESSAGES, timeout=10, max_tokens=2000)
        self.assertEqual(hits, [10])


if __name__ == "__main__":
    unittest.main()

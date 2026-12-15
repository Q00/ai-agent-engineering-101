import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import judge


class CompletedMetaTurnTests(unittest.TestCase):
    def test_only_final_schema_message_from_completed_turn_is_used(self):
        with TemporaryDirectory() as temp:
            events = Path(temp, "codex.jsonl")
            rows = [
                {"type": "turn.started"},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "Inspecting evidence."}},
                {"type": "item.completed", "item": {"type": "agent_message", "text": '{"action":"none"}'}},
                {"type": "turn.completed"},
            ]
            events.write_text("\n".join(map(json.dumps, rows)) + "\n")
            self.assertEqual(judge.completed_proposal(events), {"action": "none"})

    def test_interrupted_or_non_object_response_is_rejected(self):
        with TemporaryDirectory() as temp:
            events = Path(temp, "codex.jsonl")
            item = {"type": "item.completed", "item": {"type": "agent_message", "text": '{"action":"none"}'}}
            for rows in ([item, {"type": "turn.failed"}],
                         [dict(item, item=dict(item["item"], text="[]")), {"type": "turn.completed"}]):
                events.write_text("\n".join(map(json.dumps, rows)) + "\n")
                with self.assertRaises(ValueError):
                    judge.completed_proposal(events)

"""The household buyer pays the first checkout_jwt among a task's artifacts (research/sources/customer.py buy()).
12/3: customers who declined the first item paid it instead of the second (0 of 17 later checkouts were ever paid).
kit_host keeps one data artifact per task, and a decline replaces it with a note holding no checkout."""
import asyncio
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest

from a2a.server.tasks.task_manager import append_artifact_to_task
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.types import Task, TaskArtifactUpdateEvent

import kit_host
import test_conversations_replay as replay


class Queue:
    def __init__(self):
        self.events = []

    async def enqueue_event(self, event):
        self.events.append(event)


class SingleArtifactTests(unittest.TestCase):
    def test_a_new_data_artifact_replaces_the_old_one(self):
        self.assertTrue(kit_host.single_data_artifact())
        self.assertTrue(kit_host.single_data_artifact())            # idempotent
        queue = Queue()
        updater = TaskUpdater(event_queue=queue, task_id="t1", context_id="c1")
        from a2a.helpers import new_data_part
        asyncio.run(updater.add_artifact(parts=[new_data_part({"checkout_jwt": "first"})], name="data"))
        asyncio.run(updater.add_artifact(parts=[new_data_part({"checkout_jwt": "second"})], name="data"))
        task = Task(id="t1", context_id="c1")
        for event in queue.events:
            self.assertIsInstance(event, TaskArtifactUpdateEvent)
            append_artifact_to_task(task, event)
        self.assertEqual(len(task.artifacts), 1)
        self.assertIn("second", str(task.artifacts[0]))
        self.assertNotIn("first", str(task.artifacts[0]))


class DeclineWithdrawsTests(unittest.TestCase):
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_a_decline_answer_carries_no_checkout_but_a_withdrawal(self):    # 최옥숙 08:03
        first, second = self.talk("tofu", "연두부 있나요? 등급, 가격 알려주시고 결제서도 부탁해요.",
                                  "두부는 다섯 팩 묶음이라 이번엔 안 살게요. 채소는 지금 판매 재고가 없나요?")
        self.assertTrue(self.jwt(first))
        self.assertIsNone(self.jwt(second))
        self.assertEqual((second.get("data") or {}).get("type"), "checkout_withdrawn")

    def test_a_decline_with_a_new_item_carries_only_the_new_checkout(self):
        first, second = self.talk("tea", "연두부 있나요? 등급, 가격 알려주시고 결제서도 부탁해요.",
                                  "두부는 다섯 팩 묶음이라 이번엔 안 살게요. 동서 둥굴레차 50T 한 상자 결제서 부탁해요.")
        self.assertTrue(self.jwt(first))
        self.assertTrue(self.jwt(second))
        self.assertNotEqual(self.jwt(first), self.jwt(second))


if __name__ == "__main__":
    unittest.main()

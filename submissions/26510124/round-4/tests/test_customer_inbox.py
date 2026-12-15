"""No live network: reproduce HTTP-loop stalls and concurrent inquiry delivery."""
import asyncio
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from local_support import ROOT, offline_context
from role_runtime import CustomerInbox, MultiRoleMind, SharedToolbox, kit
from sale_handler import NAME
from test_roles import FixtureModel


class IntakeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.ctx=offline_context();self.ctx.update(shop_url='https://shop.fixture.invalid',addresses={'shop':'fixture'})
        self.shared=SharedToolbox(self.root,self.ctx)
        agent=json.loads((ROOT/'agent.json').read_text())
        self.mind=MultiRoleMind(self.root,agent,None,self.shared,self.ctx,['shop'],model_factory=FixtureModel)
        self.shop=self.mind.minds['shop']

    def event(self,text='쌀 가격 알려주세요'):
        return kit.Event('a2a','fixture buyer',text,{'sku':'RICE'})

    def test_busy_market_tool_does_not_block_http_loop_or_customer_queue(self):
        held=threading.Event();release=threading.Event()
        def market_tool():
            with self.shared.execution_lock:
                held.set();release.wait(4)
        thread=threading.Thread(target=market_tool);thread.start();self.assertTrue(held.wait(1))
        event=self.event()
        async def probe():
            loop=asyncio.get_running_loop();tick=loop.create_future();start=time.monotonic()
            loop.call_later(0.03,lambda:tick.set_result(time.monotonic()-start))
            self.assertIs(self.mind.deliver(event),event)
            self.assertLess(await tick,0.3,'intake must not block the HTTP event loop')
            self.assertTrue(await asyncio.to_thread(event.intake_done.wait,1))
            self.assertFalse(release.is_set())
            self.assertIn(event,self.shop.fresh(),'request queued while trading lock is still held')
            self.assertIsNone(event.answer,'queueing cannot invent a quote or sale')
        try:
            with patch.object(self.shared.safety,'status',side_effect=AssertionError('busy means skip automatic quote')):
                asyncio.run(probe())
        finally:release.set();thread.join(2)
        self.assertFalse((self.root/'.local/wallet-attempts.jsonl').exists())
        rows=json.loads((self.root/'.local/demand-inbox.json').read_text())
        self.assertEqual(rows[0]['id'],event.id)

    def test_slow_auto_reply_is_off_http_thread_and_expired_request_not_forwarded(self):
        entered=threading.Event();release=threading.Event();event=self.event();event.data=None
        self.shared.tools={NAME:{'perm':{'handles':['a2a'],'timeout':3}}}
        def slow(*args):
            entered.set();release.wait(3)
            return {'reply':'synthetic quote','state':'input_required'}
        async def probe():
            self.mind.deliver(event)
            self.assertTrue(await asyncio.to_thread(entered.wait,1))
            start=time.monotonic();await asyncio.sleep(0.02)
            self.assertLess(time.monotonic()-start,0.3)
            event.done.set()  # The endpoint already returned its timeout answer.
            release.set()
            self.assertTrue(await asyncio.to_thread(event.intake_done.wait,1))
        try:
            with patch.object(self.shared.safety,'status',return_value={}), \
                 patch('role_runtime.role_context',return_value='{}'),patch('role_runtime.sale_answer',side_effect=slow):
                asyncio.run(probe())
        finally:release.set()
        self.assertIsNone(event.answer);self.assertEqual(self.shop.fresh(),[])
        self.assertNotIn(event.id,self.shop.pending)

    def test_concurrent_intake_keeps_all_inquiries_once_without_losing_atomic_writes(self):
        events=[self.event('쌀 문의 '+str(i)) for i in range(20)]
        threads=[threading.Thread(target=self.mind.deliver,args=(e,)) for e in events]
        for thread in threads:thread.start()
        for thread in threads:thread.join(2)
        for event in events:self.assertTrue(event.intake_done.wait(3))
        received=self.shop.fresh()
        self.assertEqual(len(received),20);self.assertEqual({e.id for e in received},{e.id for e in events})
        rows=json.loads((self.root/'.local/demand-inbox.json').read_text())
        self.assertEqual({r['id'] for r in rows},{e.id for e in events})
        explicit=json.loads((self.root/'.local/customer-demand.json').read_text())
        self.assertEqual({r['event_id'] for r in explicit},{e.id for e in events})

    def test_handler_exception_preserves_request_and_worker_serves_next(self):
        self.shared.tools={NAME:{'perm':{'handles':['a2a'],'timeout':3}}}
        with patch.object(self.shared.safety,'status',side_effect=ValueError('synthetic bad observation')):
            for i in range(2):
                event=self.event(str(i));self.mind.deliver(event)
                self.assertTrue(event.intake_done.wait(1))
                self.assertEqual(self.shop.fresh(),[event])

    def test_queue_full_returns_clear_busy_reply_without_starting_unbounded_workers(self):
        entered=threading.Event();release=threading.Event()
        def receive(event):entered.set();release.wait(3)
        inbox=CustomerInbox(receive)
        first=self.event();inbox.deliver(first);self.assertTrue(entered.wait(1))
        worker=inbox.worker;events=[first]
        try:
            for i in range(128):
                event=self.event(str(i));events.append(event);inbox.deliver(event)
            rejected=self.event();inbox.deliver(rejected)
            self.assertIs(inbox.worker,worker);self.assertTrue(rejected.done.is_set())
            self.assertIn('접수하지 못했습니다',rejected.answer['reply'])
        finally:
            release.set()
            for event in events:self.assertTrue(event.intake_done.wait(2))

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from repair_budget import RepairBudget
import test_roles
from test_roles import decision
from role_runtime import PolicyModel, kit


class RepairBudgetTests(unittest.TestCase):
    def test_new_hashes_restart_and_fake_success_cannot_reset_three_attempt_limit(self):
        with tempfile.TemporaryDirectory() as temp, patch('repair_budget.time.time', return_value=100) as clock:
            for i in range(3):
                clock.return_value = 100 + i
                budget = RepairBudget(temp)
                self.assertIsNone(budget.admit('shop_evidence', now=100 + i))
                budget.installed_reader('shop_evidence')
                budget.observed('shop_evidence')
            budget = RepairBudget(temp)
            self.assertIn('limit reached', budget.admit('shop_evidence', now=105)['error'])
            self.assertTrue(RepairBudget(temp).status(now=110)['backoff'])
            self.assertIsNone(budget.admit('shop_evidence', now=3703))

    def test_skipping_required_observation_also_exhausts_the_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            budget = RepairBudget(temp)
            self.assertIsNone(budget.admit('shop_reader'))
            budget.installed_reader('shop_reader')
            for _ in range(2): self.assertIn('Call the installed', budget.admit('shop_reader')['error'])
            self.assertIn('limit reached', budget.admit('shop_reader')['error'])

    def test_global_limit_prevents_renaming_workaround_and_corruption_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            budget = RepairBudget(temp)
            for i in range(12): self.assertIsNone(budget.admit('shop_reader_' + str(i), now=100))
            self.assertIn('limit reached', budget.admit('shop_new_name', now=101)['error'])
            budget.path.write_text('broken')
            self.assertIsNotNone(budget.admit('shop_other', now=102))

    def test_cooldown_skips_model_but_waiting_customer_is_answered(self):
        # Build the real role loop, including its pending-event tracking.
        setup = test_roles.RoleTests(methodName='test_customer_reply_and_role_tagged_log_use_real_kit_loop')
        setup.setUp()
        self.addCleanup(setup.doCleanups)
        shop = setup.mind.minds['shop']
        budget = setup.toolbox.repair_budget
        for _ in range(4): budget.admit('shop_evidence')
        shop.run_once([])
        self.assertEqual(shop.raw_model.contexts, [])
        event = kit.Event('human', 'app', '아직 준비 중이야?')
        setup.mind.deliver(event); self.assertTrue(event.intake_done.wait(5))
        shop.raw_model.outputs = [decision('reply', to=event.id, text='준비 오류를 기록하고 재시도 대기 중입니다.', state='completed')]
        shop.run_once(shop.fresh())
        self.assertTrue(event.done.is_set())
        self.assertEqual(len(shop.raw_model.contexts), 1)

    def test_repair_cooldown_does_not_stop_ready_sales_or_read_only_refresh(self):
        setup = test_roles.RoleTests(methodName='test_customer_reply_and_role_tagged_log_use_real_kit_loop')
        setup.setUp(); self.addCleanup(setup.doCleanups)
        shop = setup.mind.minds['shop']; budget = setup.toolbox.repair_budget
        for _ in range(4): budget.admit('shop_evidence')
        base = setup.toolbox.safety.status(setup.toolbox.tools)
        for stage in ('ready', 'refresh_evidence'):
            shop.raw_model.outputs = [decision('sleep', seconds=30)]
            with patch.object(setup.toolbox.safety, 'status', return_value=dict(base, stage=stage, missing=[])):
                shop.run_once([])
        self.assertEqual(len(shop.raw_model.contexts), 1)  # Ready idle sales desk needs no LLM call.
        self.assertTrue(budget.status()['backoff'])
        self.assertIsNotNone(budget.admit('shop_evidence'), 'normal work must not reset forge limits')


if __name__ == '__main__': unittest.main()

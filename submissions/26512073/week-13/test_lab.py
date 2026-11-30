"""Offline wiring checks. Temporary test logs are not student trade evidence."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from lab import LampLab

ROOT=Path(__file__).resolve().parent


class LabTests(unittest.TestCase):
    def setUp(self):
        runtime=ROOT/'.runtime'
        runtime.mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=runtime,prefix='lab-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.scenario=json.loads((ROOT/'scenario.json').read_text(encoding='utf-8'))
        self.mandate=json.loads((ROOT/'mandate.json').read_text(encoding='utf-8'))

    def make(self,**kwargs):
        return LampLab(self.root,actor='offline_test',scenario=kwargs.get('scenario',self.scenario),
                       mandate=kwargs.get('mandate',self.mandate))

    def accept(self,lab):
        lab.action('ask','I want one lamp. What does it cost?')
        lab.action('accept')

    def test_automatic_trade_has_ordered_evidence_and_correct_balances(self):
        lab=self.make();self.accept(lab)
        original=copy.deepcopy(lab.contract)
        result=lab.action('pay')
        self.assertEqual(result['state'],'settled')
        self.assertEqual(result['balances'],{'user':-10000,'seller':9700,'platform':300})
        self.assertEqual(lab.contract,original)
        self.assertEqual(result['receipt']['contract_hash'],original['hash'])
        entries=[json.loads(l) for l in lab.path.read_text(encoding='utf-8').splitlines()]
        events=[e['event'] for e in entries]
        order=[events.index(e) for e in ('agreement','contract','routing_decision','settlement_ledger','settlement_event')]
        self.assertEqual(order,sorted(order))
        previous=None
        for i,entry in enumerate(entries,1):
            self.assertEqual(entry['sequence'],i)
            self.assertEqual(entry['previous_hash'],previous)
            claimed=entry.pop('entry_hash')
            data=json.dumps(entry,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')
            self.assertEqual(claimed,hashlib.sha256(data).hexdigest())
            previous=claimed

    def test_payment_requires_acceptance_and_cannot_repeat(self):
        lab=self.make()
        with self.assertRaises(ValueError):lab.action('pay')
        self.accept(lab);lab.action('pay')
        before=lab.path.read_bytes()
        with self.assertRaises(ValueError):lab.action('pay')
        self.assertEqual(len(lab.ledger.entries),3)
        self.assertEqual(lab.path.read_bytes(),before)

    def test_above_limit_waits_for_actual_confirmation_action(self):
        scenario=dict(self.scenario,total=20000)
        lab=self.make(scenario=scenario);self.accept(lab)
        result=lab.action('pay')
        self.assertEqual(result['state'],'awaiting_confirmation')
        self.assertEqual(lab.ledger.entries,[])
        self.assertEqual(lab.action('approve')['state'],'settled')

    def test_decline_or_blocked_seller_never_posts_money(self):
        lab=self.make(scenario=dict(self.scenario,total=20000));self.accept(lab)
        lab.action('pay');self.assertEqual(lab.action('decline')['state'],'cancelled')
        self.assertEqual(lab.ledger.entries,[])
        blocked=self.make(mandate=dict(self.mandate,blocked=['Afford Shop']))
        self.accept(blocked)
        self.assertEqual(blocked.action('pay')['state'],'rejected')
        self.assertEqual(blocked.ledger.entries,[])

    def test_changed_contract_is_rejected_before_ledger_write(self):
        lab=self.make();self.accept(lab)
        lab.contract['body']['offer'].update(total=9000,unit_price=9000)
        with self.assertRaisesRegex(ValueError,'hash mismatch'):lab.action('pay')
        self.assertEqual(lab.ledger.entries,[])


if __name__=='__main__':unittest.main(verbosity=2)

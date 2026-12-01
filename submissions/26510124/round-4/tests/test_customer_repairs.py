"""Reviewed repair installation is an offline forge, never a live reader call."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from customer_repairs import apply
from evidence_guard import EvidenceGuard
from local_support import ROOT,offline_context,load_kit
from role_runtime import SharedToolbox


class CustomerRepairTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        (self.root/'logs').mkdir();(self.root/'tools').mkdir()
        self.proposals=json.loads((ROOT/'strategy/customer_repairs.json').read_text())
        # Synthetic old source, using the reviewed permission object. The new
        # logic/test come unchanged from the actual model-authored repair bundle.
        for p in self.proposals:
            folder=self.root/'tools'/p['name'];folder.mkdir()
            files={'logic.py':'def run(args,kit): return {}\n','test.py':'def test(run,kit): assert run({})=={}\n',
                'permission.yml':load_kit().write_permission(p['name'],'synthetic prior version',p['args']['permission'],1,None)}
            for name,text in files.items():(folder/name).write_text(text)
            hashes={n:hashlib.sha256((folder/n).read_bytes()).hexdigest() for n in files}
            (folder/'forge.json').write_text(json.dumps({'sha256':hashes,'version':1}))
            p['expected_sha256']=hashes
        self.bundle=self.root/'repairs.json';self.bundle.write_text(json.dumps(self.proposals))
        self.shared=SharedToolbox(self.root,offline_context())

    def test_normal_forge_archives_old_source_and_restart_is_idempotent(self):
        history=self.root/'state/shop/reservations.json';history.parent.mkdir(parents=True)
        history.write_text('{"keep":"synthetic signed-history sentinel"}')
        with patch.object(self.shared,'call',side_effect=AssertionError('must not call market tools')):
            results=apply(self.shared,self.bundle)
        self.assertEqual([r['status'] for r in results],['passed','passed'],results)
        self.assertEqual([r['status'] for r in apply(self.shared,self.bundle)],['already_applied','already_applied'])
        self.assertEqual(history.read_text(),'{"keep":"synthetic signed-history sentinel"}')
        for p in self.proposals:
            self.assertTrue((self.root/'tools/.deprecated'/f"{p['name']}@1"/'logic.py').exists())
            self.assertEqual(self.shared.tools[p['name']]['version'],2)

    def test_newer_source_and_different_permissions_are_preserved(self):
        (self.shared.tools['shop_evidence']['dir']/'logic.py').write_text('# newer model repair')
        self.proposals[1]['args']['permission']['network']=['unexpected.invalid']
        self.bundle.write_text(json.dumps(self.proposals))
        with patch.object(self.shared,'forge',side_effect=AssertionError('must not overwrite')):
            self.assertEqual([r['status'] for r in apply(self.shared,self.bundle)],['source_changed','source_changed'])

    def test_latency_contract_rejects_old_timestamps_and_final_inventory_failure_stays_unknown(self):
        args=self.proposals[0]['args'];report=EvidenceGuard(self.root).verify(args,latency=True)
        self.assertTrue(report['passed'],report)
        self.assertIn('inventory_error',[r['case'] for r in report['cases']])
        # Changing only timestamps cannot pass the real-request-time check.
        modified=dict(args,logic=args['logic'].replace("'grade_observed_at':grade_at","'grade_observed_at':now"))
        self.assertNotEqual(modified['logic'],args['logic'])
        self.assertFalse(EvidenceGuard(self.root).verify(modified,latency=True)['passed'])

    def test_reader_resumes_a_verified_ledger_chain_and_rereads_a_forked_one(self):
        # 2026-12-01: at 49,500 ledger rows the page-by-page re-read hit its 100-page cap and the 180 s limit.
        args=self.proposals[0]['args'];report=EvidenceGuard(self.root).verify(args,latency=True)
        cases={r['case']:r for r in report['cases']}
        self.assertTrue(cases['resumed_ledger']['passed'] and cases['forked_ledger']['passed'],report)
        # Trusting the saved copy without asking the market for its last row again must be rejected.
        check="or rows[0].get('seq')!=tip['seq'] or rows[0].get('hash')!=tip['hash']"
        self.assertEqual(args['logic'].count(check),1)
        trusting=EvidenceGuard(self.root).verify(dict(args,logic=args['logic'].replace(check,'')))
        self.assertFalse({r['case']:r for r in trusting['cases']}['forked_ledger']['passed'],trusting)
        # The previous loop (read every page again) is correct but can no longer meet the latency contract.
        resume="   if saved:ledger=saved[:-1];after=saved[-1]['seq']-1;tip=saved[-1]\n"
        self.assertEqual(args['logic'].count(resume),1)
        rereading=EvidenceGuard(self.root).verify(dict(args,logic=args['logic'].replace(resume,'')),latency=True)
        slow={r['case']:r for r in rereading['cases']}
        self.assertTrue(slow['forked_ledger']['passed']);self.assertFalse(slow['resumed_ledger']['passed'],rereading)
        # After the harness archives old rows the saved ledger is own rows + a recent window. A reader that
        # only accepts a chain from seq 1 would re-read 100 pages on every refresh.
        self.assertTrue(cases['windowed_ledger']['passed'],report)
        self.assertFalse(slow['windowed_ledger']['passed'],rereading)

    def test_contract_failure_leaves_tools_and_budget_untouched(self):
        with patch.object(self.shared.evidence_guard,'verify',return_value={'passed':False}), \
             patch('sale_handler.verify',return_value={'passed':False}), \
             patch.object(self.shared,'forge',side_effect=AssertionError('must not install')):
            self.assertEqual([r['status'] for r in apply(self.shared,self.bundle)],['contract_failed','contract_failed'])
        self.assertTrue(all(t['version']==1 for t in self.shared.tools.values()))


if __name__=='__main__':unittest.main()

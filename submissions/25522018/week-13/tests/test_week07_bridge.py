"""Tests for the optional Week 07 local A2A evidence replay bridge."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from week07_bridge import parse_week07, generate_week07
from verify_trade import verify

SOURCE=Path(__file__).resolve().parents[1]/'logs/week07-lamp/local_a2a_excerpt.txt'
class Week07ReplayTests(unittest.TestCase):
    def test_real_local_receipt_parses(self):
        p=parse_week07(SOURCE.read_text(encoding='utf-8'))
        self.assertEqual(p['seller_ask'],130)
        self.assertEqual(p['agreed_price'],120)
        self.assertFalse(p['signature_verified'])
    def test_bridge_replay_and_refund(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'new-run'
            result=generate_week07(SOURCE,dest)
            self.assertEqual(result['amount'],120)
            self.assertEqual(result['fee'],4)
            self.assertEqual(verify(dest/'trade.jsonl')['verification'],'PASS')
            with self.assertRaises(FileExistsError): generate_week07(SOURCE,dest)
    def test_detect_source_contradiction(self):
        text=SOURCE.read_text(encoding='utf-8').replace('offer=120 <=','offer=119 <=')
        with self.assertRaises(ValueError): parse_week07(text)
    def test_replay_rejects_false_agreement_even_if_rehashed(self):
        # New valid chain hashes cannot make a fabricated price match the recorded A2A evidence.
        from mock_payment import digest
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'new-run'
            generate_week07(SOURCE,dest)
            path=dest/'trade.jsonl'
            records=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
            records[0]['data']['parsed']['agreed_price']=121
            prev='0'*64
            for rec in records:
                rec['prev_hash']=prev
                rec['record_hash']=digest({k:rec[k] for k in ('seq','kind','data','prev_hash')})
                prev=rec['record_hash']
            path.write_text('\n'.join(json.dumps(r) for r in records)+'\n',encoding='utf-8')
            with self.assertRaises(ValueError):verify(path)

if __name__=='__main__':unittest.main()

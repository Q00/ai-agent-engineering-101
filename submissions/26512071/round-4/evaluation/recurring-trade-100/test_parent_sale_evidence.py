"""Independent read-only acceptance of actual privately fetched sealed sale receipts."""
import copy,importlib.util,json,pathlib,shutil,tempfile,unittest
HERE=pathlib.Path(__file__).resolve().parent;ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('sale_checker',HERE/'parent_sale_evidence.py');s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
class SaleProof(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(dir=str(HERE));self.addCleanup(self.tmp.cleanup);self.root=pathlib.Path(self.tmp.name)
  shutil.copytree(ROOT/'demand_checkout_records',self.root/'demand_checkout_records')
  self.rows=json.loads((ROOT/'evaluation/sales-monitor-30m/price_snapshot_ledger.json').read_text())['rows'];self.files=list((HERE/'facts').glob('*.json'))
  self.aliases={'kimchyoungman',json.loads((ROOT/'evaluation/forum-engagement-claude/generation.json').read_text())['public_url']}
 def test_actual_two_sealed_receipts_match_exact_signed_checkouts(self):
  result=s.verify(self.root,self.rows,self.files,self.aliases);self.assertEqual({x['sku']for x in result},{'Gee21123c','Gfb75cab6'});self.assertTrue(all(x['checkout_hash_verified']for x in result))
 def test_tampered_receipt_cannot_become_sale_proof(self):
  body=json.loads(self.files[0].read_text());body[0]['data']['unit']='u-invented-not-an-actual-sale';p=self.root/'tampered.json';p.write_text(json.dumps(body))
  with self.assertRaisesRegex(ValueError,'sealed_commitment_mismatch'):s.verify(self.root,self.rows,[p],self.aliases)
 def test_different_jwt_cannot_bind_to_the_same_sale(self):
  body=json.loads(self.files[0].read_text());p=self.root/'demand_checkout_records'/f"{body[0]['data']['sku']}.json";j=json.loads(p.read_text());next(iter(j['reservations'].values()))['jwt']='not-the-original-jwt';p.write_text(json.dumps(j))
  with self.assertRaisesRegex(ValueError,'checkout_hash_mismatch'):s.verify(self.root,self.rows,[self.files[0]],self.aliases)
if __name__=='__main__':unittest.main()

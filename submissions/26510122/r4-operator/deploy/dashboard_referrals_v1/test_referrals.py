from pathlib import Path
from contextlib import contextmanager
import json,sqlite3,tempfile,time,unittest,hashlib
from dialogue_privacy import text,data
from collector import readonly
from referral_dashboard import service_ledger,service_conversations

class Tests(unittest.TestCase):
 def test_redaction_removes_rights_signatures_keys_contact_and_jwt_but_keeps_dialogue(self):
  code='a'*43;wallet='0x'+'1'*40;secret='sk-proj-'+'b'*40
  result=text('치약 찾습니다. 권리코드 '+code+' '+wallet+' '+secret+' user@example.com 010-1234-5678 Bearer token-value')
  self.assertIn('치약 찾습니다.',result)
  for raw in [code,wallet,secret,'user@example.com','010-1234-5678','token-value']:self.assertNotIn(raw,result)
  self.assertEqual(data({'signature':'private','nonce':'replayable','nested':{'token':'secret'},'amount_credits':1000})['signature'],'[비공개]')
  self.assertEqual(data({'amount_credits':1000})['amount_credits'],1000)
 def fixture(self,root):
  p=root/'state/r4-referrals/referrals.sqlite3';p.parent.mkdir(parents=True)
  with sqlite3.connect(p) as db:
   db.executescript('CREATE TABLE partner(wallet TEXT,shop TEXT,url TEXT,until REAL,body TEXT);CREATE TABLE offer(partner TEXT,until REAL);CREATE TABLE referral(id TEXT,buyer TEXT,partner TEXT,created REAL,until REAL,offer TEXT,invoice TEXT,paid_tx TEXT);')
   db.execute('INSERT INTO partner VALUES(?,?,?,?,?)',('wallet','가상 협력샵','https://example.invalid',2000,'{}'))
   listing=json.dumps({'name':'가상 라켓','sku':'G1234abcd','shop':'가상 협력샵'})
   db.execute('INSERT INTO referral VALUES(?,?,?,?,?,?,?,?)',('introduced','buyer','wallet',900,1500,listing,None,None))
   db.execute('INSERT INTO referral VALUES(?,?,?,?,?,?,?,?)',('invoiced','buyer2','wallet',901,1500,listing,json.dumps({'amount_credits':200,'issued_at':950}),None))
   db.execute('INSERT INTO referral VALUES(?,?,?,?,?,?,?,?)',('paid','buyer3','wallet',902,1500,listing,json.dumps({'amount_credits':100,'issued_at':951}),'0x'+'a'*64))
  return p
 def test_invoice_is_not_income_and_read_only_metrics_are_cumulative(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);p=self.fixture(root);before=p.read_bytes();view=service_ledger(root,1000,readonly,{})
   self.assertEqual(view['metrics']['introduced'],3);self.assertEqual(view['metrics']['invoices'],2)
   self.assertEqual(view['metrics']['invoiced_credits'],300);self.assertEqual(view['metrics']['received_credits'],100)
   self.assertEqual(view['metrics']['unpaid_credits'],200);self.assertEqual(view['metrics']['received'],1)
   self.assertEqual(p.read_bytes(),before);self.assertNotIn('buyer3',json.dumps(view));self.assertNotIn('0x'+'a'*64,json.dumps(view))
   received=next(r for r in view['rows'] if r['status']=='received');self.assertIsNone(received['received_at'])
 def test_missing_service_db_is_unknown_and_not_created(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);view=service_ledger(root,time.time(),readonly,{})
   self.assertIsNone(view['metrics']);self.assertFalse((root/'state').exists())
 def test_probe_annotation_is_exact_and_audit_has_request_and_reply(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);folder=root/'runtime/referral-service';folder.mkdir(parents=True);now=time.time()
   row={'schema':'r4.referral.audit.v1','id':'a'*32,'task_key':'known','at':now-5,'finished_at':now-4,'action':'paid','status':'fee_received','actor_key':'actor','referral_key':'ref','request_text':'실제 요청','response_text':'실제 응답','request_data':{'signature':'secret'},'response_data':{'amount_credits':100}}
   (folder/'conversations.jsonl').write_text(json.dumps(row)+'\n');(folder/'operator-probes.json').write_text(json.dumps({'task_keys':['different']}))
   rows,coverage,clocks=service_conversations(root,now,readonly);self.assertFalse(rows['a'*32]['probe']);self.assertEqual(len(rows['a'*32]['messages']),2);self.assertNotIn('secret',json.dumps(rows));self.assertIn(('paid','ref'),clocks)
   (folder/'operator-probes.json').write_text(json.dumps({'task_keys':['known']}));rows,_,clocks=service_conversations(root,now,readonly);self.assertTrue(rows['a'*32]['probe']);self.assertEqual(clocks,{})
if __name__=='__main__':unittest.main()

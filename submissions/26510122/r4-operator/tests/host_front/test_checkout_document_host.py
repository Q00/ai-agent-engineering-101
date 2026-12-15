"""Contract reuse cannot mint, reserve, leak another owner's JWT, or replay settlement."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"src/r4_operator_host"))
from checkout_document_host import ExistingDocuments, document_choice, grade_note

class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name).resolve()/"ledger.sqlite3"
        self.right="x"*43;self.other="y"*43
        body={"id":"sale1","shop":"outseop-r4","claim":"C","item":"G00000001","price":999,"unit":"unit1",
              "cert":{"cert":{"grade":"A","sku":"G00000001"}}}
        encoded=base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
        self.jwt="synthetic."+encoded+".not-a-signature"
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE sale(id TEXT,owner TEXT,sku TEXT,grade TEXT,price INTEGER,unit TEXT,jwt TEXT,status TEXT,created REAL,expected_wei TEXT,fee_wei TEXT)")
            db.execute("INSERT INTO sale VALUES(?,?,?,?,?,?,?,?,?,?,?)",("sale1",sha256(self.right.encode()).hexdigest(),"G00000001","C",999,"unit1",self.jwt,"issued",1000,"780","18"))
        self.path.chmod(0o600);self.docs=ExistingDocuments(self.path)
    def tearDown(self):self.tmp.cleanup()
    def choice(self,action="replay",index=0):return json.dumps({"document":{"action":action,"index":index}})
    def test_replay_byte_exact_and_ledger_unchanged(self):
        before=self.path.read_bytes();rows=self.docs.read(self.right)
        out=document_choice(self.choice(),self.docs,self.right,rows)
        self.assertEqual(out["data"]["checkout_jwt"],self.jwt)
        self.assertTrue(out["data"]["original_contract_reused"])
        self.assertEqual(before,self.path.read_bytes())
        self.assertNotIn(self.jwt,json.dumps(self.docs.facts(rows)))
        self.assertNotIn(self.right,json.dumps(self.docs.facts(rows)))
        self.assertIn("거래등급은 C",out["reply"]);self.assertIn("인증등급은 A",out["reply"])
    def test_food_certificate_without_grade_remains_valid(self):
        payload=json.loads(base64.urlsafe_b64decode(self.jwt.split(".")[1]+"="*(-len(self.jwt.split(".")[1])%4)))
        payload["cert"]["cert"].update(grade=None,kind="food")
        jwt="synthetic."+base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")+".not-a-signature"
        with sqlite3.connect(self.path) as db:db.execute("UPDATE sale SET jwt=?",(jwt,))
        rows=self.docs.read(self.right)
        out=document_choice(self.choice(),self.docs,self.right,rows)
        self.assertEqual(out["data"]["checkout_jwt"],jwt)
        self.assertIn("미기재(식품 인증)",out["reply"])
    def test_duplicate_fields_fail_closed(self):
        with self.assertRaises(ValueError):
            document_choice('{"document":{"action":"explain_grades"},"document":{"action":"explain_grades"}}',None,None,[])
    def test_wrong_or_absent_owner_cannot_read(self):
        for right in (None,"bad",self.other):
            rows=self.docs.read(right);self.assertEqual(rows,[])
            with self.assertRaises(ValueError):document_choice(self.choice(),self.docs,right,rows)
    def test_settled_between_model_and_render_is_not_replayed(self):
        rows=self.docs.read(self.right)
        with sqlite3.connect(self.path) as db:db.execute("UPDATE sale SET status='settled'")
        out=document_choice(self.choice(),self.docs,self.right,rows)
        self.assertNotIn("checkout_jwt",out["data"]);self.assertIn("settled",out["reply"])
    def test_changed_contract_is_not_replayed(self):
        rows=self.docs.read(self.right)
        with sqlite3.connect(self.path) as db:db.execute("UPDATE sale SET grade='B'")
        with self.assertRaises(ValueError):document_choice(self.choice(),self.docs,self.right,rows)
    def test_index_and_extra_fields_fail_closed(self):
        rows=self.docs.read(self.right)
        for index in (True,-1,1,0.0):
            with self.assertRaises(ValueError):document_choice(self.choice(index=index),self.docs,self.right,rows)
        with self.assertRaises(ValueError):document_choice('{"document":{"action":"replay","index":0},"a":"quote"}',self.docs,self.right,rows)
    def test_anonymous_policy_neither_claims_stock_nor_returns_jwt(self):
        out=document_choice('{"document":{"action":"explain_grades"}}',None,None,[])
        self.assertEqual(out["data"],{"payment_request":{"status":"not_issued"}})
        self.assertIn("기존 권리코드",out["reply"])
        self.assertNotIn("현재 재고",out["reply"])
    def test_new_contract_note_matches_native_grade_and_keeps_supply_certificate(self):
        note=grade_note(self.jwt,"G00000001","C",999,"unit1")
        self.assertIn("claim=C",note);self.assertIn("cert.cert.grade=A",note)
        with self.assertRaises(ValueError):grade_note(self.jwt,"G00000001","A",999,"unit1")

if __name__=="__main__":unittest.main()

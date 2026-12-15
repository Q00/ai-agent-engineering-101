"""Parent semantic controls independent of author test matrix; no network/wallet/signer."""
from pathlib import Path
import sys,json,unittest,copy
T=Path(__file__).resolve().parent;R=T.parents[2]
sys.path[:0]=[str(T/'candidate'),str(R)]
import demand_facts as d
N=2000.;S='Ge7c7a1f6';DM={'obs':['d1'],'sku':S,'grade':'A','max_credits':9000,'min_life_s':100};A={'sku':S,'quote_id':'fixture-q','prior_settlement':None}
L={'ids':{'d1':'fixture-incoming'},'prior':{S:None}}
Q={'authenticated':True,'quote_id':'fixture-q','sku':S,'grade':'A','credits':8000,'quoted_at':N-1,'quote_expires_at':N+60,'expires_at':N+200}
RESULT={}
class ParentControls(unittest.TestCase):
 def test_parent_matrix(self):
  cases=[('positive',{},False),('no_quote',{'quote_facts':None},True),('unknown_ledger',{'ledger_state':'UNKNOWN'},True),('missing_ledger',{'ledger_state':None},True),('no_demand',{'dm':None},True),('budget',{'quote_facts':dict(Q,credits=9001)},True),('grade',{'quote_facts':dict(Q,grade='C')},True),('life',{'quote_facts':dict(Q,expires_at=N+99)},True),('expired_quote',{'quote_facts':dict(Q,quote_expires_at=N)},True),('stock',{'inventory':[{'sku':S,'unit':'fixture-unit'}]},True),('malformed_inv',{'inventory':{}},True),('futurequote',{'quote_facts':dict(Q,quoted_at=N+1)},True),('nanquote',{'quote_facts':dict(Q,quoted_at=float('nan'))},True),('boolquote',{'quote_facts':dict(Q,quoted_at=True)},True),('negativecost',{'quote_facts':dict(Q,credits=-1)},True),('other_sku',{'quote_facts':dict(Q,sku='Gee21123c')},True),('wrong_qid',{'args':dict(A,quote_id='fixture-Q')},True),('typo_proof',{'args':dict(A,prior_settlement='o-typo')},True),('missing_condition',{'dm':{k:v for k,v in DM.items() if k!='grade'}},True),('null_conditions_missingquote',{'dm':dict(DM,grade=None,max_credits=None,min_life_s=None),'quote_facts':None},True)]
  for name,kw,reject in cases:
   with self.subTest(name=name):
    x=dict(dm=DM,args=A,lease_demand=L,quote_facts=Q,inventory=[],ledger_state='CLEAR',now=N);x.update(kw)
    v=d.validate_demand_match(**copy.deepcopy(x));RESULT[name]=v
    self.assertEqual(v is not None,reject)
if __name__=='__main__':
 r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ParentControls))
 (T/'PARENT_SEMANTIC_CONTROLS.json').write_text(json.dumps({'ran':r.testsRun,'semantic_cases':len(RESULT),'pass':r.wasSuccessful(),'results':RESULT},indent=2));sys.exit(not r.wasSuccessful())

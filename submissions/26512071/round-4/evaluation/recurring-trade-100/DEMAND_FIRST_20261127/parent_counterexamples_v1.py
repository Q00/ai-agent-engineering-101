from pathlib import Path
import sys,json
T=Path(__file__).resolve().parent;R=T.parents[2]
sys.path[:0]=[str(T/'candidate'),str(R)]
import demand_facts as d
n=1000.;s='Ge7c7a1f6';dm={'obs':['d1'],'sku':s,'grade':None,'max_credits':None,'min_life_s':None};a={'sku':s,'quote_id':'q1','prior_settlement':None};l={'ids':{'d1':'fixture-refusal'},'prior':{s:None}};q={'authenticated':True,'quote_id':'q1','sku':s,'grade':'A','credits':-1,'quoted_at':n,'expires_at':n-1}
cases={'missing_quote_all_conditions_null':(None,[],None),'expired_quote_negative_cost':(q,[],None),'future_quote':(dict(q,quoted_at=n+900),[],None),'NaN_quote':(dict(q,quoted_at=float('nan')),[],None),'malformed_inventory':(q,{},None),'missing_ledger':(q,[],None)}
out={k:d.validate_demand_match(dm,a,l,z[0],z[1],z[2],n) for k,z in cases.items()}
(T/'PARENT_COUNTEREXAMPLES_V1.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

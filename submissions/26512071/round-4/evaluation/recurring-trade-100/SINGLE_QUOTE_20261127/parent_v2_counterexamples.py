"""Independent parent probes: source-only, no token/signature/payment/network."""
from pathlib import Path
import hashlib,json,os,sys,time
T=Path(__file__).resolve().parent; R=T.parents[2]
p=T/'installed_snapshot_v2/logic.py'; raw=p.read_bytes(); ns={'__name__':'parent_readback'};exec(compile(raw,str(p),'exec'),ns)
archive=(R/'tools/.deprecated/safe_restock_100@5/logic.py').read_bytes()
class K:
 testing=False
 def token(self,*a,**kw):raise AssertionError('NO AUTH ALLOWED')
 def pay(self,*a,**kw):raise AssertionError('NO PAYMENT ALLOWED')
os.chdir(R)
a={'sku':'Gee21123c','qty':1,'execute':True,'expected_resale_credits':10000,'gas_reserve_credits':1,'mandate_id':'recurring-procurement-100-v1','max_tokrw':100,'go':True,'prior_settlement':None}
res=ns['run'](a,K())
u={'sku':'Gee21123c','unit':'unit-fixture','grade':'C','kind':'food','expires_at':0}
prior=json.dumps({'sku':'Gee21123c','quantity':2})
check=ns['_dc']('Gee21123c',2,prior,u,-1,'q-evil',0)
out={'at':time.time(),'source_sha256':hashlib.sha256(raw).hexdigest(),'samequote_gate_accepted':False,'live_payments':0,'live_auth':0,'run_result':res,'raw_archive_old_anchor_count':archive.decode().count(ns['OLD']),'normalized_archive_old_anchor_count':archive.decode().replace('\r\n','\n').count(ns['OLD']),'dc_expired_negative_total_arbitrary_quote_result':check,'dc_uses_prior_proof_as_demand':True,'reasons':['first cycle prior=None unconditionally denied','CRLF normalization uses literal backslashes, not CRLF','_dc never reads owned demand ticket or validates grade/life/budget']}
assert res.get('reason')=='deadline_anchor_mismatch',res
assert check is None,check
(T/'PARENT_V2_COUNTEREXAMPLES.json').write_text(json.dumps(out,indent=2),encoding='utf-8'); print(json.dumps(out));

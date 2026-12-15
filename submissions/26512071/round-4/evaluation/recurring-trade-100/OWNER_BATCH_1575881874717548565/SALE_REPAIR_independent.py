"""Hermes independent acceptance probes; does not alter production or author source."""
import asyncio, json, pathlib, sys, hashlib
here=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import sell_phase as sp
import test_sell_phase as t
async def composition():
    hits=[]
    async def inner(scope,receive,send):
        hits.append(True)
        for m in sp.hm._json_response(200,{'products':[]}): await send(m)
    held=sp.hm._patch_agent_app(lambda:inner)()
    admitted={'Ge7c7a1f6':{'unit':'u-test','price':9692}}
    wrapped=sp.sell_phase_app(held,lambda:admitted)
    out=[]
    async def receive(): return {'type':'http.request','body':json.dumps({'sku':'Ge7c7a1f6'}).encode(),'more_body':False}
    async def send(m): out.append(m)
    await wrapped({'type':'http','method':'POST','path':'/'},receive,send)
    return {'status':out[0]['status'],'inner_hit_count':len(hits)}
r={'maintenance_composition':asyncio.run(composition())}
t.Admission.setUpClass()
try:
    case=t.Admission()
    snap=case.snap()
    for unit in snap['units']: unit['cert']['sig']='definitely-not-a-valid-signature'; unit.pop('cost',None)
    result=case.admit(s=snap)
    r['invalid_cert_missing_cost_fixture_admitted']={'active':result['active'],'admitted_skus':list(result['admitted'])}
finally:t.Admission.tearDownClass()
r['verdict']='REJECT_DEPLOYMENT: HTTP echo test is not real SDK checkout; maintenance composition still 503; cert signature not verified and actual cost optional; no exact deployment implementation'
r['claude_run']={'exit_code':0,'model':'claude-opus-5-5','turns':24,'cost_usd':1.4915252}
r['independent_regressions']={'sell_phase':{'tests':19,'exit':0},'hold_maintenance':{'tests':46,'exit':0},'parent_next_window_check':{'exit':0,'public_closed':True,'source_manifest':'69f168a8b2848789cf523453d8f4380ad0bd213f8d13508386e2b5144d0b3a14'}}
r['correction']='Author script_sha_stale claim is not established by current --check; parent already updated pin per task and current --check exits0. Do not repin control based on author stale claim.'
(here/'SALE_REPAIR_INDEPENDENT_REJECTION.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(r,ensure_ascii=False,indent=2))

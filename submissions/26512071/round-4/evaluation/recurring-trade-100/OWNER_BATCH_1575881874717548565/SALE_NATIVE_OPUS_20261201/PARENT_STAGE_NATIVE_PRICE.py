"""Parent read-only recomputation of the EXISTING officially forged market pricing rule.
Never publishes, activates Root, requests a quote, signs, joins or pays. Output is PRIVATE STAGING.
A native rule proposal is NOT a fresh Model reply: keep their provenance separate.
"""
import json,os,sys,time,copy,shutil,urllib.request,urllib.parse,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
SCRATCH=Path('C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')
os.environ.update(TMP=str(SCRATCH),TEMP=str(SCRATCH),TMPDIR=str(SCRATCH))
sys.path[:0]=[str(HERE),str(HERE.parent),str(ROOT)]
import price_snapshot as ps,price_reader as reader,sale_service as ss,batch_cli

def main():
    out=SCRATCH/('native-price-staging-'+str(time.time_ns()));out.mkdir()
    original=ps.load_bounds(ROOT)
    for file in ('price_snapshot.py','price_snapshot_child.py','price_reader.py','frozen/adaptive_price_refresh@4.logic.py'):
        target=out/file;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/file,target)
    seed=ROOT/ps.LEDGER_CACHE
    if seed.is_file():shutil.copyfile(seed,out/ps.LEDGER_CACHE)
    def fetch(url,params):
        with urllib.request.urlopen(url+'?'+urllib.parse.urlencode(params),timeout=20)as response:
            return json.load(response)
    ledger=ps.collect_ledger(str(out),fetch,original['ledger']['url'],original['ledger']['page_limit'],90)
    started=time.time();status,inventory=batch_cli._rpc('GET','inventory',timeout=20)
    if status!=200 or inventory.get('ok')is not True:raise RuntimeError('authenticated_inventory_unavailable')
    units=[u for u in inventory['units']if u.get('unit')==ss.UNIT]
    if len(units)!=1 or units[0].get('sku')!=ss.SKU or units[0].get('grade')!=ss.GRADE:
        raise RuntimeError('exact_unit_grade_unavailable')
    if not ss.sn.verify_cert(units[0],ss.SKU,'kimchyoungman'):
        raise RuntimeError('exact_unit_market_certificate_rejected')
    # Use the already independently chain/supplier/cert-bound amount; mutable old
    # bounds are NEVER the proof of that acquisition amount. Existing Runtime
    # derives the fresh whole-shop storage upper bound with the real SDK fee.
    ceiling=original['skus'][ss.SKU]['ceiling_credits']
    costs=ss.cost_check(inventory,ceiling,ss.UNIT)
    bound=copy.deepcopy(original)
    bound['skus'][ss.SKU]['all_in_cost_credits']=costs['acquisition_paid_plus_gas']
    bound['skus'][ss.SKU]['cost_upper_bound_credits']=sum(costs[k]for k in ('acquisition_paid_plus_gas','due_upper','future_storage_upper'))
    ps.atomic_write(str(out/ps.BOUNDS),bound)
    inv={'ok':True,'raw':inventory,'raw_sha256':ps.sha_bytes(ps.canon(inventory)),'fetched_at':started}
    ps.atomic_write(str(out/'authenticated_inventory_private.json'),inv)
    ps.atomic_write(str(out/'cost_upper_bound_facts.json'),costs)
    proposal=ps.propose(str(out),bound,ledger,inv,own_shops=('kimchyoungman',
          'https://reconstruction-hundreds-nicholas-pickup.trycloudflare.com'))
    # Exercise the unchanged consumer in this PRIVATE clone only. This does NOT
    # adopt a Root release or convert the native result into a fresh Model reply.
    activation={'schema':reader.SCHEMAS[0],'owner_message_id':'1575301022505508996',
        'accepted':True,'generation_only':False,'reader_sha256':ps.sha_file(ROOT/'price_reader.py'),
        **ps.closure_hashes(str(out))}
    path=out/reader.ACTIVATION;path.parent.mkdir(parents=True,exist_ok=True);ps.atomic_write(str(path),activation)
    mode,prices=reader.state(str(out),grades={u['unit']:u['grade']for u in inventory['units']})
    entry=proposal.get('prices',{}).get(ss.SKU)
    result={'private_stage':str(out),'publication':False,'root_activation_changed':False,
        'source_kind':'unchanged_officially_forged_native_rule_not_a_new_Model_reply',
        'official_model_selection':None,'native_price':entry.get('price')if entry else None,
        'native_basis':entry.get('basis_label')if entry else None,
        'private_reader_mode':mode,'private_reader_price':prices.get(ss.SKU),
        'ledger_complete':ledger.get('complete'),'ledger_cursor':ledger.get('cursor'),
        'ledger_rows':len(ledger.get('rows',[])),'ledger_error':ledger.get('error'),
        'proposal_status':proposal['status'],'selected_rejection':proposal.get('rejected',{}).get(ss.SKU),
        'cost_upper':bound['skus'][ss.SKU]['cost_upper_bound_credits'],
        'fresh_storage_due_upper':costs['due_upper'],'future_storage_upper':costs['future_storage_upper'],
        'original_rule_sha256':ps.sha_file(ps.SOURCE)}
    if entry is not None:
        assert entry['price']==proposal['raw_native_output']['prices'][ss.SKU]['price']==prices.get(ss.SKU)
        result['fresh_runtime_handoff_cost_check']=ss.cost_check(inventory,entry['price'],ss.UNIT)
    ps.atomic_write(str(out/'RESULT.json'),result)
    print(json.dumps({k:v for k,v in result.items()if k!='fresh_runtime_handoff_cost_check'},ensure_ascii=False))
    return 0 if entry and prices.get(ss.SKU)==entry['price']else 4

if __name__=='__main__':raise SystemExit(main())

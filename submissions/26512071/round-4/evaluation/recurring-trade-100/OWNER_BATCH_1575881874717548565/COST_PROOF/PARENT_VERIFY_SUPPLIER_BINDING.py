import sys,json,hashlib,time
from pathlib import Path
root=Path('C:\\Users\\qkrgk\\Projects\\agent-course-round4\\submissions\\26512071\\round-4');d=root/'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565'
sys.path[:0]=[str(root),str(root.parents[2]/'scripts/round4')]
import httpx
r=httpx.get('https://market.ourolabs.ai/api/ledger',params={'after':10125,'limit':1},timeout=20);r.raise_for_status();rows=r.json();assert isinstance(rows,list)
hits=[z for z in rows if z.get('seq')==10126];assert len(hits)==1
row=hits[0];x=row['data'];assert row['seq']==10126 and row['kind']=='supply'
assert x['shop']=='kimchyoungman' and x['sku']=='Ge7c7a1f6' and x['units']==['u-dd53f4c44960']
assert x['tx_hash']=='0x85d1756a6e930dd3196febd07f2ac2fffda276b7f351be217a6ef2144e571adc'
proof=json.loads((d/'COST_PROOF/PARENT_FRESH_CHAIN_CERT_VERIFICATION.json').read_bytes())
assert int(proof['acquisition_credits'])==int(x['total'])+int(x['storage'])
private=Path('C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/round4_cost_proof');private.mkdir(exist_ok=True)
private_file=private/('supplier_ledger_10126_'+str(time.time_ns())+'.json');private_file.write_bytes(r.content)
report={'status':'independent_supplier_backend_unit_transaction_binding_verified','unit':x['units'][0],'sku':x['sku'],'tx_hash':x['tx_hash'],'supplier_ledger_seq':row['seq'],'supplier_origin':'https://market.ourolabs.ai/api/ledger','raw_sha256':hashlib.sha256(r.content).hexdigest(),'private_raw_path':str(private_file),'acquisition_payment_credits':proof['acquisition_credits'],'supply_total_excluding_old_storage_credits':x['total'],'storage_paid_in_that_transaction_credits':x['storage'],'actual_gas_credits':proof['actual_gas_credits'],'acquisition_plus_actual_gas_credits':proof['acquisition_plus_gas_credits'],'signed_unit_certificate_verified':True,'current_unit_storage_allocation_verified':False,'active_gradeC_demand_verified':False,'sale_ready':False,'publication_allowed':False}
(d/'COST_PROOF/PARENT_INDEPENDENT_SUPPLIER_BINDING.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report));print('PUBLIC_SUPPLY_DATA_KEYS',list(x))

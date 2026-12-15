"""Parent factual expansion adapter; unchanged native4 chooses prices. Never buys/signs.
Invoke after fresh authenticated inventory; without --apply this never changes live price files.
"""
import datetime,hashlib,json,pathlib,sqlite3,sys,time,urllib.request
from decimal import Decimal
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import price_snapshot as ps,price_refresh_hook as hook,price_reader
TARGETS={'Gee21123c':13210,'Gfb75cab6':9900}
def main():
 con=sqlite3.connect((ROOT/'.kit/demand_led_small_lot_50_v1.sqlite3').as_uri()+'?mode=ro',uri=True)
 rows=con.execute('select i.sku,i.total_wei,o.status from intents i left join outcomes o on o.intent_id=i.id').fetchall();con.close()
 assert all(z[2]=='confirmed'for z in rows),'UNRESOLVED_FINANCIAL_LIABILITY'
 new={sku:int(wei)for sku,wei,status in rows if sku in TARGETS and status=='confirmed'}
 if not new:print('NO_CONFIRMED_NEW_STOCK; live prices unchanged');return
 response=pathlib.Path(sys.argv[1]);data=json.loads(response.read_text(encoding='utf-8'))['data'];assert data['status']==200
 captured=response.stat().st_mtime;assert 0<=time.time()-captured<120,'Authenticated inventory capture too old'
 units=data['inventory']['units'];b=ps.load_bounds(str(ROOT));gen=json.loads((ROOT/'evaluation/forum-engagement-claude/generation.json').read_text())
 with urllib.request.urlopen('https://market.ourolabs.ai/api/chain',timeout=10)as rr:credit_wei=json.load(rr)['credit_wei']
 assert type(credit_wei)is int and credit_wei>0
 proof={}
 for sku,wei in new.items():
  held=[u for u in units if u.get('sku')==sku];assert len(held)==1
  u=held[0];assert u['kind']=='food'and u['expires_at']>time.time()and u['grade']in ['A','B','C']
  intent=json.loads((ROOT/f'demand_supply_records/demand_supply_intent_{sku}.json').read_text());assert intent['state']=='SETTLED'and intent['sku']==sku
  upper=float(Decimal(wei)/Decimal(credit_wei))
  b['skus'][sku]={'unit':u['unit'],'kind':'food','offered_warranty_hours':0,'all_in_cost_credits':upper,'cost_upper_bound_credits':upper,'ceiling_credits':TARGETS[sku]}
  proof[sku]={'unit':u['unit'],'grade':u['grade'],'goods_cost_credits':u['cost'],'conservative_all_in_credits':upper,'cost_is_padded_gas_upper_bound_not_actual_spend':True,'supply_tx_hash':intent.get('tx_hash')}
 stage=ROOT/'evaluation/inventory-expansion-20261126'/('price-stage-'+datetime.datetime.now().strftime('%Y%m%dT%H%M%S'));stage.mkdir()
 ps.atomic_write(str(stage/ps.BOUNDS),b)
 ledger=ps.collect_ledger(str(ROOT),hook._ledger_fetch,b['ledger']['url'],500,30)
 inv=ps.collect_inventory(lambda:data);inv['fetched_at']=captured;assert time.time()-captured<120
 aliases={'kimchyoungman',gen['public_url']}
 for row in ledger.get('rows',[]):
  d=row.get('data',{})
  if row.get('kind')=='join'and d.get('name')=='kimchyoungman'and d.get('role')=='shop'and isinstance(d.get('url'),str):aliases.add(d['url'])
 proposal=ps.propose(str(stage),b,ledger,inv,own_shops=aliases)
 assert set(new)<=set(proposal['prices']),(proposal['status'],proposal['rejected'])
 release=json.loads((ROOT/price_reader.ACTIVATION).read_text());assert release['accepted']is True and release['generation_only']is False
 release['original_bounds_sha256']=hashlib.sha256((stage/ps.BOUNDS).read_bytes()).hexdigest()
 (stage/price_reader.ACTIVATION).parent.mkdir(parents=True,exist_ok=True)
 ps.atomic_write(str(stage/price_reader.ACTIVATION),release)
 for key,path in price_reader.CLOSURE.items():
  assert release[key]==hashlib.sha256((stage/path if key=='original_bounds_sha256'else ROOT/path).read_bytes()).hexdigest()
 grades={u['unit']:u['grade']for u in units};dry=price_reader._proposal_prices(str(stage),release,time.time(),grades);assert set(new)<=set(dry)
 report={'prices':dry,'acquisitions':proof,'source':'unchanged actual native4, real ledger and authenticated inventory','applied':False}
 if '--apply'in sys.argv:
  for rel in [ps.BOUNDS,ps.PROPOSAL,price_reader.ACTIVATION]:
   p=ROOT/rel;(stage/('previous-'+pathlib.Path(rel).name)).write_bytes(p.read_bytes())
  # Preserve the previous immutable manifest; bind the updated bounds in a new manifest.
  oldmanifest=ROOT/release['source_manifest'];manifest=json.loads(oldmanifest.read_text());manifest[ps.BOUNDS]=release['original_bounds_sha256'];ps.atomic_write(str(stage/'source-manifest.json'),manifest);release['source_manifest']=str((stage/'source-manifest.json').relative_to(ROOT));release['additional_stock_owner_message_id']='1575344517656088787'
  for rel in [ps.BOUNDS,ps.PROPOSAL]:
   temp=ROOT/(rel+'.expansion.tmp');temp.write_bytes((stage/rel).read_bytes());temp.replace(ROOT/rel)
  ps.atomic_write(str(ROOT/price_reader.ACTIVATION),release)
  assert price_reader.state(str(ROOT),grades=grades)[1]==dry
  report['applied']=True
 ps.atomic_write(str(stage/'PRICE-TRANSITION.json'),report);print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()

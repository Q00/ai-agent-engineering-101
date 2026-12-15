"""ROLLING_SALE round 40 (owner chat 2026-12-07 "둘 다 막아": block buys above the listed price, and SKUs with more than 2
units in stock). 2026-12-06/07 the buyer bought G9cb0dff4 x7 (none sold, listed 6,256 while paying 8,337-11,608) and
G6ccdd589 / Ge578a809 / G51f68711 / G612e869d / Gf11a31cc above their listed prices.
PARENT_NEXT_WINDOW_RUN now narrows the catalog given to the Market AI BEFORE any decision/quote:
 (a) stock cap: SKUs with > MAX_STOCK_UNITS (2) of our units in the authenticated inventory are removed;
 (b) price cap: a SKU we list is removed when our most recent paid unit cost for it (ledger batch_hold_receipts
     facts.cost, the market's last real price to us) is >= our current listed price for that SKU.
 The market price is only known at quote time, so (b) uses the last real purchase price as the estimate; the existing
 quote gate stays unchanged. Inventory unreadable -> clean no-quote (fail closed). Empty catalog -> clean no-quote.
r34 exclusion, r38 listed-first, budget, MIN_OPEN_S/MIN_EXEC_S unchanged. Preimage == live runner 8a35b1f83d0f12c8."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
n = 'PARENT_NEXT_WINDOW_RUN.py'
(HERE / 'preserved_r39').mkdir(exist_ok=True)
assert hashlib.sha256((D / n).read_bytes()).hexdigest().startswith('8a35b1f83d0f12c8'), n
shutil.copyfile(D / n, HERE / 'preserved_r39' / n)
shutil.copyfile(D / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""def catalog_rows(raw):
""", """MAX_STOCK_UNITS=2  # r40 owner chat "둘 다 막아": no buy of a SKU with more than 2 units in stock
def listed_prices():
 try:
  a=json.loads((Path(__file__).resolve().parent/'SALE_NATIVE_OPUS_20261201'/'service_state'/'SALE_SERVICE_ACTIVATION.json').read_bytes())
  return {o['sku']:o['price']for o in a.get('offers')or[]if isinstance(o,dict)and isinstance(o.get('sku'),str)and type(o.get('price'))is int}
 except(OSError,ValueError):return {}
def last_paid_costs():
 out={}
 con=sqlite3.connect(transport.DB_PATH.as_uri()+'?mode=ro',uri=True)
 try:rows=con.execute('select sku,facts from batch_hold_receipts order by id').fetchall()
 finally:con.close()
 for sku,f in rows:
  try:
   j=json.loads(f);c=j.get('cost');k=len(((j.get('confirm_body')or{}).get('units'))or[])or 1
   c=-(-c//k)if type(c)is int else None  # per-unit share of a lot total (fees included)
  except(ValueError,TypeError,AttributeError):c=None
  if type(c)is int:out[sku]=c
 return out
def stock_counts():
 code,inv=cli._rpc('GET','inventory')
 if code!=200 or not isinstance(inv,dict)or not isinstance(inv.get('units'),list):raise RuntimeError('inventory_unavailable')
 out={}
 for u in inv['units']:
  if isinstance(u,dict)and u.get('grade')in('A','B','C')and isinstance(u.get('sku'),str):out[u['sku']]=out.get(u['sku'],0)+1
 return out
def catalog_rows(raw):
"""),
("""   save({'state':'no_valid_market_decision_no_quote','reason':'r38_slots_full_no_listed_sku_in_catalog','window':window,'new_quotes':0,'new_payments':0});return
""", """   save({'state':'no_valid_market_decision_no_quote','reason':'r38_slots_full_no_listed_sku_in_catalog','window':window,'new_quotes':0,'new_payments':0});return
 try:stock=stock_counts()  # r40: stock cap + listed-price cap, before any decision/quote
 except Exception as e:
  save({'state':'no_valid_market_decision_no_quote','reason':'r40_inventory_unavailable:'+type(e).__name__,'window':window,'new_quotes':0,'new_payments':0});return
 prices,costs=listed_prices(),last_paid_costs()
 r40_dropped={x['sku']:('stock>%d'%MAX_STOCK_UNITS if stock.get(x['sku'],0)>MAX_STOCK_UNITS else 'last_cost>=listed')
              for x in catalog if stock.get(x['sku'],0)>MAX_STOCK_UNITS or(x['sku']in prices and x['sku']in costs and costs[x['sku']]>=prices[x['sku']])}
 catalog=[x for x in catalog if x['sku']not in r40_dropped]
 (WORK/'R40_FILTER.json').write_text(json.dumps({'dropped':r40_dropped,'kept':[x['sku']for x in catalog]},ensure_ascii=False),encoding='utf-8')
 if not catalog:
  save({'state':'no_valid_market_decision_no_quote','reason':'r40_all_skus_blocked','r40_dropped':r40_dropped,'window':window,'new_quotes':0,'new_payments':0});return
"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])

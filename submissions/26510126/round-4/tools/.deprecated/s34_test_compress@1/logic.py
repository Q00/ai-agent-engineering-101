from pathlib import Path

def run(args,kit):
 p=Path('test_customer_handler_test.py'); s=p.read_text(); before=len(s)
 changes=[("C={'live':[0,0],'candidate':[0,0]}","C={x:[0,0] for x in ('live','candidate')}"),("('test_handler_inventory.json',inventory),('test_prices.json',P),('test_checkout_locks.json',L)","*zip(('test_handler_inventory.json','test_prices.json','test_checkout_locks.json'),(inventory,P,L)),"),("p.get('item') in a and u.get('sku')==p.get('item')","p.get('item') in a and u.get('sku')==p['item']"),("p.get('claim')==u.get('grade') and p.get('cert')==u.get('cert')","all(p.get(x)==u.get(y) for x,y in (('claim','grade'),('cert','cert')))"),("and '배추김치' in n and '2kg' in n.replace(' ','') and '총각김치' not in n","and '배추김치' in n and '2kg' in n.replace(' ','') and '총각김치' not in n")]
 for a,b in changes:
  if a in s:s=s.replace(a,b)
 compile(s,str(p),'exec'); p.write_text(s); return {'before':before,'after':len(s)}
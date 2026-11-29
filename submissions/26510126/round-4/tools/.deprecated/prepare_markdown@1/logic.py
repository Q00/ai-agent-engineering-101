from pathlib import Path

def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text(encoding='utf-8')
 a="  floor=math.ceil((cost+210)/.99);p=entry.get('price') if isinstance(entry,dict) and entry.get('grade')==grade else None"
 b="  if u.get('expires_at') and 0 < u['expires_at']-now < 5400 and u.get('sku') in prices and isinstance(prices[u['sku']],dict) and prices[u['sku']].get('urgent_unsold') is True:return 250\n"+a
 assert a in p;p=p.replace(a,b)
 Path('test_handler_choice_logic.py').write_text(p,encoding='utf-8')
 t=Path('tools/customer_handler/test.py').read_text(encoding='utf-8')
 t=t.replace("p['price']>=math.ceil((u['cost']+210)/.99)","(p['price']>=math.ceil((u['cost']+210)/.99) or (u.get('expires_at',0)-time.time()<5400 and p['price']==250 and json.load(open('prices.json')).get(u['sku'],{}).get('urgent_unsold') is True))")
 Path('test_handler_choice_test.py').write_text(t,encoding='utf-8');return {'ok':True,'files':['test_handler_choice_logic.py','test_handler_choice_test.py']}

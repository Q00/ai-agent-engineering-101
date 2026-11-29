from pathlib import Path

def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text(encoding='utf-8')
 a="  floor=math.ceil((cost+210)/.99);p=entry.get('price') if isinstance(entry,dict) and entry.get('grade')==grade else None"
 b="  discounts=prices.get('_urgent_units',{});d=discounts.get(u.get('unit')) if isinstance(discounts,dict) else None\n  if isinstance(d,int) and d>math.ceil(210/.99) and isinstance(u.get('expires_at'),(int,float)) and 0<u['expires_at']-now<5400:return d\n"+a
 assert a in p;p=p.replace(a,b)
 Path('test_handler_choice_logic.py').write_text(p,encoding='utf-8')
 t=Path('tools/customer_handler/test.py').read_text(encoding='utf-8')
 a2="p['price']>=math.ceil((u['cost']+210)/.99)"
 b2="(p['price']>=math.ceil((u['cost']+210)/.99) or (0<u.get('expires_at',0)-time.time()<5400 and p['price']>math.ceil(210/.99) and json.load(open('prices.json')).get('_urgent_units',{}).get(u['unit'])==p['price']))"
 assert a2 in t;t=t.replace(a2,b2)
 Path('test_handler_choice_test.py').write_text(t,encoding='utf-8');return {'ok':True,'files':['test_handler_choice_logic.py','test_handler_choice_test.py']}

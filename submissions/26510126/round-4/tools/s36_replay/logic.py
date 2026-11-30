import json,base64,time,math,importlib.util
from pathlib import Path
from unittest.mock import patch
import httpx

def run(args,kit):
 q=lambda p:json.loads(Path(p).read_text()); inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); inv.raise_for_status(); data=inv.json(); units={u['unit']:u for u in data['units']}; locks=q('checkout_locks.json'); held=q('archive/gen1-20261128/cutover.json')['held']; labels=q('test_o18_labels.json'); prices=q('prices.json'); rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]; rows=[x for x in rows if float(x.get('ts',0))>=1795867200]
 def load(path):
  s=importlib.util.spec_from_file_location('replay',path); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m.run
 versions={'live':load('tools/customer_handler/logic.py')}
 if not args.get('live_only'): versions['candidate']=load('test_handler_choice_logic.py')
 class K:
  testing=True; market=kit.market; name=kit.name; shop_url=kit.shop_url
  def token(self,r):return 'stub'
  def sign_jwt(self,p,r):return 'x.'+base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=')+'.x'
 counts={k:{'right':0,'wrong':0} for k in versions}; bad=[]
 with patch.object(httpx,'get',return_value=inv):
  for i,row in enumerate(rows):
   for ver,f in versions.items():
    for path,obj in [('test_handler_inventory.json',data),('test_prices.json',prices),('test_checkout_locks.json',locks)]:Path(path).write_text(json.dumps(obj))
    start=time.monotonic(); reply=f({'text':row.get('text',''),'task_id':'strict-replay'},K()); elapsed=time.monotonic()-start; token=(reply.get('data') or {}).get('checkout_jwt')
    if not token:continue
    p=json.loads(base64.urlsafe_b64decode(token.split('.')[1]+'===')); u=units.get(p.get('unit'),{}); uid=u.get('unit'); cost=u.get('cost'); price=p.get('price'); e=u.get('expires_at'); label=labels.get(str(i),[]); label=[label] if isinstance(label,str) else label; name=u.get('name',''); new=q('test_checkout_locks.json'); hours=(e-time.time())/3600 if isinstance(e,(int,float)) else None; discount=hours is not None and 0<hours<=12 and type(price) is int and price*99>21000 and prices.get('_urgent_units',{}).get(uid)==price
    ok=bool(i in {21,22,57,62,85,90,99,103,104,108,111,114} and uid and p.get('item') in label and u.get('sku')==p.get('item') and uid not in locks and uid not in held and isinstance(cost,(int,float)) and type(price) is int and (price>=math.ceil((cost+210)/.99) or discount) and ((hours is not None and hours>0) or (u.get('kind')=='goods' and e is None)) and p.get('claim')==u.get('grade') and p.get('cert')==u.get('cert') and new.get(uid,[None])[0]==p.get('id') and {k:v for k,v in new.items() if k!=uid}==locks and elapsed<20)
    if i==57:ok=ok and '찰보리빵' in name and '12입' in name
    if i==62:ok=ok and '배추김치' in name and '총각김치' not in name and '2kg' in name
    if i==99:ok=ok and '907g' in name and '1통' in name
    if i in (90,103,104,111,114):ok=ok and all(x in name for x in ('찌개용','돼지고기','1kg'))
    if i==108:ok=ok and '찌개용' in name and '1kg' in name and u.get('grade')=='B' and price==8068 and hours is not None and abs(hours-(16.4-(time.time()-float(row['ts']))/3600))<=.2
    if i==114:ok=ok and '튀김소보로' in reply.get('reply','') and ('확인되지 않았' in reply.get('reply','') if not any('튀김소보로' in x.get('name','') for x in data['units']) else True)
    counts[ver]['right' if ok else 'wrong']+=1
    if not ok:bad.append({'index':i,'version':ver,'text':row.get('text'),'item':p.get('item')})
 result={'counts':counts,'total':len(rows),'bad':bad}; Path('test_s36_replay.json').write_text(json.dumps(result,ensure_ascii=False)); return result
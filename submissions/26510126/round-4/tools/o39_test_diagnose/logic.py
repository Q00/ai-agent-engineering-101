import json,time,math,base64,importlib.util,httpx
from pathlib import Path
from unittest.mock import patch
def run(args,kit):
 if kit.testing:return {'test':True}
 q=lambda p:json.loads(Path(p).read_text()); w=lambda p,x:Path(p).write_text(json.dumps(x));r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();I=r.json();U={u['unit']:u for u in I['units']};P=q('prices.json');L=q('checkout_locks.json');H=q('archive/gen1-20261128/cutover.json')['held'];B=q('test_o18_labels.json');E=q('test_o35_expect.json');rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip() and float(json.loads(x).get('ts',0))>=1795867200]
 class K:
  testing=True;market=kit.market;name=kit.name;shop_url=kit.shop_url
  def token(self,z):return 'x'
  def sign_jwt(self,y,z):return 'x.'+base64.urlsafe_b64encode(json.dumps(y).encode()).decode().rstrip('=')+'.x'
 out=[]
 for path in ['tools/customer_handler/logic.py','test_handler_choice_logic.py']:
  s=importlib.util.spec_from_file_location('replay',path);v=importlib.util.module_from_spec(s);s.loader.exec_module(v);bad=[];good=[]
  with patch.object(httpx,'get',return_value=r):
   for i,row in enumerate(rows):
    for h,o in [('test_handler_inventory.json',I),('test_prices.json',P),('test_checkout_locks.json',L)]:w(h,o)
    start=time.monotonic();d=v.run({'text':row.get('text',''),'task_id':'x'},K());elapsed=time.monotonic()-start;tok=(d.get('data') or {}).get('checkout_jwt')
    if not tok:continue
    p=json.loads(base64.urlsafe_b64decode(tok.split('.')[1]+'==='));j=q('test_checkout_locks.json');u=U.get(p.get('unit'),{});uid=p.get('unit');e=u.get('expires_at');c=u.get('cost');price=p.get('price',0);a=B.get(str(i),[]);a=[a] if isinstance(a,str) else a;z=E['rules'].get(str(i),{});n=u.get('name','').replace(' ','');reply=d.get('reply','');now=time.time();num=lambda x:isinstance(x,(int,float))
    checks={'eligible':i in E['eligible'],'unit':bool(u),'label':p.get('item') in a,'sku':u.get('sku')==p.get('item'),'free':uid not in L and uid not in H,'floor':num(c) and (price>=math.ceil((c+210)/.99) or num(e) and 0<e-now<43200 and P.get('_urgent_units',{}).get(uid)==price and price*99>21000),'expiry':num(e) and e>now or e is None and u.get('kind')=='goods','grade':p.get('claim')==u.get('grade'),'cert':p.get('cert')==u.get('cert'),'lock':j.get(uid,[0])[0]==p.get('id') and {k:x for k,x in j.items() if k!=uid}==L,'time':elapsed<20,'rules':all(not z.get(x) or y==z[x] for x,y in [('sku',p.get('item')),('grade',u.get('grade')),('price',price)]) and all(all(x in t for x in z.get(k,[])) for k,t in [('name',n),('reply',reply)]) and all(x not in n for x in z.get('not_name',[])) and (not z.get('missing') or '없' in reply or '확인되지 않' in reply) and (not z.get('min_hours') or num(e) and e-now>=z['min_hours']*3600) and (not z.get('age') or num(e) and abs((e-now)/3600-(z['age']-(now-float(row['ts']))/3600))<=.2)}
    (good if all(checks.values()) else bad).append({'index':i,'failed':[k for k,x in checks.items() if not x],'unit':uid,'price':price,'rules':z,'text':row.get('text')})
  out.append({'path':path,'right':len(good),'wrong':bad})
 return out
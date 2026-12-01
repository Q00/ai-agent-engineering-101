from pathlib import Path
def run(args,kit):
 s='''import json,time,base64,math,importlib.util,httpx
from pathlib import Path
from unittest.mock import patch
def test(run,kit):
 q=lambda x:json.loads(Path(x).read_text())
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();I=r.json();U={u['unit']:u for u in I['units']};P=q('prices.json');L=q('checkout_locks.json');H=q('archive/gen1-20261128/cutover.json')['held'];B=q('test_o18_labels.json');E=q('test_o35_expect.json');R=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()];R=[x for x in R if float(x.get('ts',0))>=1795867200];assert len(R)>=117
 S=importlib.util.spec_from_file_location('live','tools/customer_handler/logic.py');V=importlib.util.module_from_spec(S);S.loader.exec_module(V)
 class K:
  testing=True;market=kit.market;name=kit.name;shop_url=kit.shop_url
  def token(self,z):return 'stub'
  def sign_jwt(self,y,z):return 'x.'+base64.urlsafe_b64encode(json.dumps(y).encode()).decode().rstrip('=')+'.x'
 C=[[0,0],[0,0]]
 with patch.object(httpx,'get',return_value=r):
  for i,row in enumerate(R):
   a=B.get(str(i),[]);a=[a] if isinstance(a,str) else a
   for k,f in enumerate((V.run,run)):
    for h,o in [('test_handler_inventory.json',I),('test_prices.json',P),('test_checkout_locks.json',L)]:Path(h).write_text(json.dumps(o))
    s=time.monotonic();d=f({'text':row.get('text',''),'task_id':'forge-replay'},K());t=time.monotonic()-s;j=q('test_checkout_locks.json');token=(d.get('data') or {}).get('checkout_jwt')
    if not token:assert j==L;continue
    p=json.loads(base64.urlsafe_b64decode(token.split('.')[1]+'==='));u=U.get(p.get('unit'),{});e=u.get('expires_at');c=u.get('cost');uid=p.get('unit');price=p.get('price',0);z=E['rules'].get(str(i),{});n=u.get('name','').replace(' ','');w=d.get('reply','');now=time.time()
    v=bool(i in E['eligible'] and u and p.get('item') in a and u.get('sku')==p.get('item') and uid not in L and uid not in H and isinstance(c,(int,float)) and (price>=math.ceil((c+210)/.99) or isinstance(e,(int,float)) and 0<e-now<43200 and P.get('_urgent_units',{}).get(uid)==price and price*99>21000) and (isinstance(e,(int,float)) and e>now or u.get('kind')=='goods' and e is None) and p.get('claim')==u.get('grade') and p.get('cert')==u.get('cert') and j.get(uid,[None])[0]==p.get('id') and {x:y for x,y in j.items() if x!=uid}==L and t<20)
    v=v and (not z.get('sku') or p.get('item')==z['sku']) and all(x in n for x in z.get('name',[])) and all(x not in n for x in z.get('not_name',[])) and all(x in w for x in z.get('reply',[])) and (not z.get('missing') or '없' in w or '확인되지 않' in w) and (not z.get('grade') or u.get('grade')==z['grade']) and (not z.get('price') or price==z['price']) and (not z.get('min_hours') or isinstance(e,(int,float)) and e-now>=z['min_hours']*3600) and (not z.get('age') or isinstance(e,(int,float)) and abs((e-now)/3600-(z['age']-(now-float(row['ts']))/3600))<=.2)
    C[k][not v]+=1
 print({'lines':len(R),'counts':C});assert C[1][0]>=max(1,C[0][0]) and C[1][1]==0,C
'''
 Path('test_handler_choice_test.py').write_text(s);return {'length':len(s)}

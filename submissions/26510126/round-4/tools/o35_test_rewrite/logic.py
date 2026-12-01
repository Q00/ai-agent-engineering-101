from pathlib import Path
import ast
def run(args,kit):
 s='''import json,time,base64,math,importlib.util,httpx
from pathlib import Path
from unittest.mock import patch
def test(run,kit):
 q=lambda p:json.loads(Path(p).read_text())
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();I=r.json();U={u['unit']:u for u in I['units']};P=q('prices.json');L=q('checkout_locks.json');H=q('archive/gen1-20261128/cutover.json')['held'];B=q('test_o18_labels.json');E=q('test_o35_expect.json');R=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()];R=[x for x in R if float(x.get('ts',0))>=1795867200];assert len(R)>=117
 S=importlib.util.spec_from_file_location('live','tools/customer_handler/logic.py');V=importlib.util.module_from_spec(S);S.loader.exec_module(V)
 class K:
  testing=True;market=kit.market;name=kit.name;shop_url=kit.shop_url
  def token(self,z):return 'stub'
  def sign_jwt(self,y,z):return 'x.'+base64.urlsafe_b64encode(json.dumps(y).encode()).decode().rstrip('=')+'.x'
 C=[[0,0],[0,0]];T=(int,float)
 with patch.object(httpx,'get',return_value=r):
  for i,row in enumerate(R):
   a=B.get(str(i),[]);a=[a] if isinstance(a,str) else a
   for k,f in enumerate((V.run,run)):
    for h,o in [('test_handler_inventory.json',I),('test_prices.json',P),('test_checkout_locks.json',L)]:Path(h).write_text(json.dumps(o))
    s=time.monotonic();d=f({'text':row.get('text',''),'task_id':'forge-replay'},K());t=time.monotonic()-s;j=q('test_checkout_locks.json');token=(d.get('data') or {}).get('checkout_jwt')
    if not token:assert j==L;continue
    p=json.loads(base64.urlsafe_b64decode(token.split('.')[1]+'==='));uid=p.get('unit');u=U.get(uid,{});e=u.get('expires_at');c=u.get('cost');price=p.get('price',0);z=E['rules'].get(str(i),{});n=u.get('name','').replace(' ','');w=d.get('reply','');now=time.time()
    v=i in E['eligible'] and bool(u) and p.get('item') in a and u.get('sku')==p.get('item') and uid not in L and uid not in H and isinstance(c,T) and (price>=math.ceil((c+210)/.99) or isinstance(e,T) and 0<e-now<43200 and P.get('_urgent_units',{}).get(uid)==price and price*99>21000) and (isinstance(e,T) and e>now or u.get('kind')=='goods' and e is None) and all(p.get(x)==u.get(y) for x,y in [('claim','grade'),('cert','cert')]) and j.get(uid,[None])[0]==p.get('id') and {x:y for x,y in j.items() if x!=uid}==L and t<20
    v=v and (not z.get('sku') or p.get('item')==z['sku']) and all(all(x in v for x in z.get(k,[])) for k,v in [('name',n),('reply',w)]) and all(x not in n for x in z.get('not_name',[])) and (not z.get('missing') or '없' in w or '확인되지 않' in w) and all(not z.get(x) or y==z[x] for x,y in [('grade',u.get('grade')),('price',price)]) and (not z.get('min_hours') or isinstance(e,T) and e-now>=z['min_hours']*3600) and (not z.get('age') or isinstance(e,T) and abs((e-now)/3600-(z['age']-(now-float(row['ts']))/3600))<=.2)
    C[k][not v]+=1
 print({'lines':len(R),'counts':C});assert C[1][0]>=max(1,C[0][0]) and C[1][1]==0,C
'''
 ast.parse(s);p=Path('test_o35_rewrite_fixture.py' if kit.testing else 'test_handler_choice_test.py');p.write_text(s);return {'length':len(s)}
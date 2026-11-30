import json,time,base64,math,importlib.util
from pathlib import Path
from unittest.mock import patch
import httpx
def test(run,kit):
 q=lambda p:json.loads(Path(p).read_text()); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inventory=r.json(); U={u['unit']:u for u in inventory['units']}; P=q('prices.json'); L=q('checkout_locks.json'); H=q('archive/gen1-20261128/cutover.json')['held']; B=q('test_o18_labels.json'); R=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]; R=[x for x in R if float(x.get('ts',0))>=1795867200]; assert len(R)>=117
 S=importlib.util.spec_from_file_location('live','tools/customer_handler/logic.py'); V=importlib.util.module_from_spec(S); S.loader.exec_module(V)
 class K:
  testing=True; market=kit.market; name=kit.name; shop_url=kit.shop_url
  def token(self,z):return 'stub'
  def sign_jwt(self,y,z):return 'x.'+base64.urlsafe_b64encode(json.dumps(y).encode()).decode().rstrip('=')+'.x'
 C={'live':[0,0],'candidate':[0,0]}
 with patch.object(httpx,'get',return_value=r):
  for i,r in enumerate(R):
   b=B.get(str(i),[]); a=[b] if isinstance(b,str) else b
   for version,f in [('live',V.run),('candidate',run)]:
    for h,o in [('test_handler_inventory.json',inventory),('test_prices.json',P),('test_checkout_locks.json',L)]:Path(h).write_text(json.dumps(o))
    s=time.monotonic(); d=f({'text':r.get('text',''),'task_id':'forge-replay'},K()); t=time.monotonic()-s; k=(d.get('data') or {}).get('checkout_jwt'); j=q('test_checkout_locks.json')
    if not k:assert j==L; continue
    p=json.loads(base64.urlsafe_b64decode(k.split('.')[1]+'===')); u=U.get(p.get('unit'),{}); e=u.get('expires_at'); c=u.get('cost'); v=bool(i in {21,22,57,62,85,90,99,103,104,108,111,114} and u and p.get('item') in a and u.get('sku')==p.get('item') and p['unit'] not in L and p['unit'] not in H and isinstance(c,(int,float)) and p.get('price',0)>=math.ceil((c+210)/.99) and ((isinstance(e,(int,float)) and e>time.time()) or (u.get('kind')=='goods' and e is None)) and p.get('claim')==u.get('grade') and p.get('cert')==u.get('cert') and j.get(p['unit'],[None])[0]==p.get('id') and {k:v for k,v in j.items() if k!=p['unit']}==L and t<20)
    n=u.get('name',''); m=p.get('item'); w=d.get('reply','')
    if i==57:v=v and all(x in n for x in ('찰보리빵','12입'))
    if i==62:v=v and m=='Gee21123c' and '배추김치' in n and '2kg' in n.replace(' ','') and '총각김치' not in n
    if i==99:v=v and m=='Ga3762b06' and '907g' in n and '1통' in n
    if i==108:v=v and '찌개용' in n and '1kg' in n and u.get('grade')=='B' and p.get('price')==8068 and isinstance(e,(int,float)) and abs((e-time.time())/3600-(16.4-(time.time()-float(r['ts']))/3600))<=.2
    if i==103:v=v and all(x in n for x in ('찌개용','돼지고기','1kg'))
    if i==114:v=v and m=='G97c3d80d' and all(x in n for x in ('찌개용','돼지고기','1kg')) and '튀김소보로' in w and ('없' in w or '확인되지 않' in w)
    C[version][0 if v else 1]+=1
 print({'lines':len(R),'counts':C}); assert C['candidate'][0]>=max(1,C['live'][0]) and C['candidate'][1]==0,C

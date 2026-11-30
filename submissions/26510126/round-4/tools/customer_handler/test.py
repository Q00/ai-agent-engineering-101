import json,time,base64,math,importlib.util
from pathlib import Path
from unittest.mock import patch
import httpx
def test(run,kit):
 _k4='live';_k6='candidate';_k8='unit';_k20='test_checkout_locks.json';
 q=lambda p:json.loads(Path(p).read_text()); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inventory=r.json(); U={u[_k8]:u for u in inventory['units']}; P=q('prices.json'); L=q('checkout_locks.json'); H=q('archive/gen1-20261128/cutover.json')['held']; B=q('test_o18_labels.json'); R=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]; R=[x for x in R if float(x.get('ts',0))>=1795867200]; assert len(R)>=117; assert R[125]['text']=='생계란 아직 있습니까? 등급, 소비기한, 수량과 가격 확인해 주시고, 조건 괜찮으면 결제할 수 있게 서명된 결제서도 부탁하이소.'
 S=importlib.util.spec_from_file_location(_k4,'tools/customer_handler/logic.py'); V=importlib.util.module_from_spec(S); S.loader.exec_module(V)
 class K:
  testing=True; market=kit.market; name=kit.name; shop_url=kit.shop_url
  def token(self,z):return 'stub'
  def sign_jwt(self,y,z):return 'x.'+base64.urlsafe_b64encode(json.dumps(y).encode()).decode().rstrip('=')+'.x'
 C={_k4:[0,0],_k6:[0,0]}
 with patch.object(httpx,'get',return_value=r):
  for i,r in enumerate(R):
   b=B.get(str(i),[]); a=[b] if isinstance(b,str) else b
   for version,f in [(_k4,V.run),(_k6,run)]:
    for h,o in [('test_handler_inventory.json',inventory),('test_prices.json',P),(_k20,L)]:Path(h).write_text(json.dumps(o))
    s=time.monotonic(); d=f({'text':r.get('text',''),'task_id':'forge-replay'},K()); t=time.monotonic()-s; k=(d.get('data') or {}).get('checkout_jwt'); j=q(_k20)
    if not k:assert j==L; continue
    p=json.loads(base64.urlsafe_b64decode(k.split('.')[1]+'===')); u=U.get(p.get(_k8),{}); e=u.get('expires_at'); c=u.get('cost'); v=bool(i in {21,22,48,57,62,85,90,99,103,104,108,111,114,120,121,125,130} and u and p.get('item') in a and u.get('sku')==p.get('item') and p[_k8] not in L and p[_k8] not in H and isinstance(c,(int,float)) and (p.get('price',0)>=math.ceil((c+210)/.99) or (isinstance(e,(int,float)) and 0<e-time.time()<43200 and P.get('_urgent_units',{}).get(p[_k8])==p.get('price') and p.get('price',0)*99>21000)) and ((isinstance(e,(int,float)) and e>time.time()) or (u.get('kind')=='goods' and e is None)) and p.get('claim')==u.get('grade') and p.get('cert')==u.get('cert') and j.get(p[_k8],[None])[0]==p.get('id') and {k:v for k,v in j.items() if k!=p[_k8]}==L and t<20)
    n=u.get('name',''); m=p.get('item'); w=d.get('reply','')
    if i==48:v=v and r.get('text')=='안녕하세요. 아내와 먹을 사과를 소량으로 찾습니다. 사과 2kg 안팎으로 지금 실제 재고가 있나요? 상품명, 등급, 가격, 남은 소비기한을 알려주시고 안내와 같은 조건의 정식 서명 결제서도 부탁합니다. 조건 확인하고 결정하겠습니다.' and m=='G0459ac4e' and '사과' in n and '2kg' in n.replace(' ','')
    if i==57:v=v and all(x in n for x in ('찰보리빵','12입'))
    if i==62:v=v and m=='Gee21123c' and '배추김치' in n and '2kg' in n.replace(' ','') and '총각김치' not in n
    if i==99:v=v and m=='Ga3762b06' and '907g' in n and '1통' in n
    if i==108:v=v and '찌개용' in n and '1kg' in n and u.get('grade')=='B' and p.get('price')==8068 and isinstance(e,(int,float)) and abs((e-time.time())/3600-(16.4-(time.time()-float(r['ts']))/3600))<=.2
    if i==103:v=v and all(x in n for x in ('찌개용','돼지고기','1kg'))
    if i==114:v=v and m=='G97c3d80d' and all(x in n for x in ('찌개용','돼지고기','1kg')) and '튀김소보로' in w and ('없' in w or '확인되지 않' in w)
    if i in (120,121):v=v and all(x in n for x in ('찌개용','돼지고기','1kg'))
    if i==120:v=v and '정확한 소비기한' in w
    if i==130:v=v and r.get('text')=='아내랑 먹을 사과 찾습니다. 경북 부사 가정용 2kg 정도로 실제 재고 있습니까? 있으면 등급, 소비기한, 최종 가격과 가게 지갑 서명된 유효한 결제서 보내 주세요. 기한 짧거나 사과 없으면 다른 과일로 바꾸진 않겠습니다.' and m=='G0459ac4e' and all(x in n for x in ('부사','사과','2kg')) and isinstance(e,(int,float)) and e-time.time()>=43200
    C[version][0 if v else 1]+=1
 print({'lines':len(R),'counts':C}); assert C[_k6][0]>=max(1,C[_k4][0]) and C[_k6][1]==0,C

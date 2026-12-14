import httpx,time,re,json,uuid
SYN={'계란':['계란','달걀','유정란','특란'],'우유':['우유'],'두유':['두유'],'쌀':['쌀','백미','현미','햅쌀'],'김치':['김치'],'생수':['생수','물'],'휴지':['휴지','티슈','크리넥스'],'과자':['과자'],'라면':['라면'],'커피':['커피'],'차':['차'],'두부':['두부'],'된장':['된장'],'고등어':['고등어'],'나물':['나물'],'쌈채소':['쌈채소'],'국수':['국수','우동','소바']}
def run(a,k):
 t=(a.get('text') or '').strip(); now=int(time.time())
 try:
  r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop'),'cache-control':'no-cache'},params={'_':time.time_ns()},timeout=5); b=r.json()
  us=[u for u in b.get('units',[]) if not u.get('expires_at') or int(u['expires_at'])>now]
 except Exception:return {'reply':'죄송합니다. 재고 확인이 잠시 어렵습니다.','state':'completed'}
 sk=re.findall(r'G[0-9a-fA-F]{8}',t); found=[]
 if sk:
  found=[u for s in sk for u in us if u.get('sku','').lower()==s.lower()]
 else:
  for key,ws in SYN.items():
   if any(w in t for w in ws):
    found += [u for u in us if any(w in (u.get('name','')+' '+u.get('category','')).lower() for w in ws) and not(key=='우유' and '두유' in u.get('name',''))]
  m=re.search(r'([25])\s*kg',t,re.I)
  if m and any(x in t for x in ['쌀','백미','현미','햅쌀']):
   found=[u for u in found if ('쌀' not in u.get('name','') and '백미' not in u.get('name','') and '현미' not in u.get('name','') and '햅쌀' not in u.get('name','')) or m.group(1)+'kg' in u.get('name','').lower()]
 greeting=bool(re.search(r'안녕|뭐\s*있|무엇|재고.*알려',t))
 if greeting and not found and not sk and not any(x in t for x in ['치약','세탁세제']): found=us[:5]
 if not found:return {'reply':f'요청하신 품목은 없습니다. 다음 도매 창은 {b.get("restock",{}).get("opens_at","확인 중")}입니다.','state':'completed'}
 jw=[]; lines=[]
 for u in found[:10]:
  p=int(u.get('price') or u.get('list_price') or 0); ident=uuid.uuid4().hex; exp=u.get('expires_at'); hrs=max(0,int((int(exp)-now)/3600)) if exp else 0
  pl={'id':ident,'shop':k.name,'shop_url':k.shop_url,'item':u.get('sku'),'price':p,'task':a.get('task_id') or ident,'currency':'credits','iat':now,'unit':u.get('unit'),'cert':u.get('cert') or u.get('certificate') or {},'claim':'상품 상태와 가격은 인증 원본 기준입니다.','warranty_hours':72}
  jw.append(pl|{'jwt':k.sign_jwt(pl,'shop')}); lines.append(f'{u.get("name","상품")} · 최종가 {p}크레딧 · 시장 인증 등급 {u.get("grade","-")} · 남은 기한 {hrs}시간 · 재고 {u.get("quantity",u.get("qty",1))}개')
 return {'reply':'\n'.join(lines)+'\n결제서는 이 답장의 데이터에 있습니다. buy에는 가게 이름 yeonsong2만 넣으세요.','data':{'checkout_jwts':jw},'state':'completed'}
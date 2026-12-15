import httpx,time,math,uuid,re

def run(args,kit):
 text=(args.get('text') or '').strip(); d=args.get('data') or {}; o=d.get('order',d) if isinstance(d,dict) else {}; q=' '.join([text]+[str(o.get(k,'')) for k in ['sku','item','name','category']]).lower()
 try: us=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units',[])
 except Exception: return {'reply':'재고 확인이 지연됩니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
 gs=[['계란','달걀'],['쌀','백미','현미'],['두부'],['김치'],['생수','먹는물'],['휴지','화장지','티슈'],['라면','국수','누들','면'],['과자','간식'],['커피'],['귀리','곡물'],['우유','두유'],['세제']]
 def sc(u):
  z=(str(u.get('name',''))+' '+str(u.get('category',''))).lower(); s=100 if str(u.get('sku','')).lower() in q else 0
  if u.get('name','').lower() in q:s=max(s,90)
  for g in gs:
   if any(x in q for x in g):
    if any(x in z for x in g):s=max(s,70)
    elif any(x in str(u.get('category','')).lower() for x in g):s=max(s,40)
  return s
 def pr(u): return math.ceil((int(u['cost'])*1.15+210)/.99)
 now=time.time(); c=[u for u in us if sc(u)>0 and (not u.get('expires_at') or u['expires_at']>now)]
 if not c:return {'reply':'조건에 맞는 재고가 없습니다. 품목명으로 말씀해 주세요.','state':'input_required'}
 c.sort(key=lambda u:(-sc(u),pr(u)));u=c[0];p=pr(u);e=u.get('expires_at');life='기한 없음' if not e else '약 %.1f시간 남음'%max(0,(e-now)/3600);cert=u.get('cert') or {};cg=(cert.get('cert') or {}).get('grade') or '등급 미기재';lp=u.get('list_price') or 0;disc=('정가 대비 %.1f%% 할인'%((1-p/lp)*100)) if lp and p<=lp else '할인 정보 없음'
 msg=f"{u.get('name')} 1개 {p:,}크레딧, {disc}. 인증서 {cg}, 현재 {u.get('grade','등급 미기재')}등급, 유통기한 {life}, 보증 24시간."
 payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':args.get('task_id') or str(uuid.uuid4()),'currency':'credits','iat':int(now),'unit':u['unit'],'cert':cert,'claim':u.get('grade'),'warranty_hours':24}
 jwt=kit.sign_jwt(payload,'shop')
 return {'reply':msg+' 바로 결제 가능한 서명 결제서입니다.','data':{'checkout_jwt':jwt,'certificate':cert,'grade':u.get('grade'),'expires_at':e,'warranty_hours':24,'price':p,'sku':u['sku']},'state':'completed'}

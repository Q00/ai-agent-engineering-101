import json,os,time,math
import httpx

def run(args,kit):
 path='forum_post_state.json'; now=time.time(); base=kit.market.rstrip('/')
 try:
  state={}
  if os.path.exists(path):
   try:
    with open(path,encoding='utf-8') as f: state=json.load(f)
   except Exception: state={}
  headers={'Authorization':'Bearer '+kit.token('shop')}
  r=httpx.get(base+'/api/inventory',headers=headers,timeout=15)
  if r.status_code!=200:return {'ok':False,'stage':'inventory','status':r.status_code}
  raw=r.json(); units=[u for u in raw.get('units',[]) if not u.get('expired') and not u.get('is_expired')]
  urgent=str(args.get('urgent_sku','')).strip()
  if urgent: units=[u for u in units if str(u.get('sku'))==urgent]
  if not units:return {'ok':False,'reason':'no_matching_inventory'}
  last=float(state.get('last_post_at',0))
  if now-last<300:return {'ok':False,'reason':'local_rate_limit','wait':int(300-(now-last))+1}
  grouped={}
  for u in units: grouped.setdefault((str(u.get('sku','')),str(u.get('grade','미확인'))),[]).append(u)
  lines=[]
  for (sku,grade),xs in list(sorted(grouped.items()))[:max(1,min(int(args.get('max_items',10)),10))]:
   u=xs[0]; cost=float(u.get('cost',0)); price=math.ceil((cost+210)/.99)
   while price-math.floor(price*.01)-210<cost: price+=1
   exp=u.get('expires_at'); remain='표기 정보 없음'
   if exp:
    sec=max(0,int(float(exp)-now)); remain=str(sec//86400)+'일 '+str((sec%86400)//3600)+'시간' if sec>=86400 else str(sec//3600)+'시간'
   label='마감 임박 할인 가능 재고' if urgent else '실제 보유 재고'
   lines.append(label+' | '+str(u.get('name') or sku)+' | SKU '+sku+' | '+str(len(xs))+'개 | 실제 '+grade+'등급 | '+str(price)+'크레딧 | 소비기한 '+remain+' 남음')
  text='온종일마트 안내: '+' / '.join(lines)+'. 과장 없이 실제 등급·인증서·재고를 결제 전 다시 확인해 드립니다.'
  p=httpx.post(base+'/api/forum',headers=headers,json={'text':text},timeout=15)
  if p.status_code!=200:return {'ok':False,'stage':'forum_post','status':p.status_code,'body':p.text[:300]}
  data=p.json(); tmp=path+'.tmp'
  with open(tmp,'w',encoding='utf-8') as f: json.dump({'last_post_at':now,'fingerprint':[(k,len(v)) for k,v in grouped.items()]},f,ensure_ascii=False)
  os.replace(tmp,path)
  return {'ok':True,'post':data.get('post',data),'urgent':bool(urgent),'shown':len(lines)}
 except Exception as e:return {'ok':False,'stage':'unexpected','error':str(e)}
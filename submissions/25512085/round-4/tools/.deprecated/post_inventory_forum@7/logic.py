import json,os,time,math
import httpx

def run(args,kit):
 path='forum_post_state.json'; now=time.time(); base=kit.market.rstrip('/')
 try:
  state={}
  if os.path.exists(path):
   try:
    with open(path,encoding='utf-8') as f: state=json.load(f)
    if not isinstance(state,dict): state={}
   except Exception: state={}
  headers={'Authorization':'Bearer '+kit.token('shop')}
  inv=httpx.get(base+'/api/inventory',headers=headers,timeout=15)
  if inv.status_code!=200:return {'ok':False,'stage':'inventory','status':inv.status_code,'body':inv.text[:500]}
  raw=inv.json(); units=raw.get('units',[]) if isinstance(raw,dict) else []
  units=[u for u in units if not u.get('expired') and not u.get('is_expired')]
  if not units:return {'ok':False,'reason':'no_inventory'}
  grouped={}
  for u in units:
   k=(str(u.get('sku','')),str(u.get('grade','미확인'))); grouped.setdefault(k,[]).append(u)
  fingerprint=sorted([{'sku':k[0],'grade':k[1],'qty':len(v)} for k,v in grouped.items()],key=lambda x:(x['sku'],x['grade']))
  if state.get('fingerprint')==fingerprint:return {'ok':False,'reason':'inventory_unchanged','items':fingerprint}
  last=state.get('last_post_at')
  if last is not None and 300-(now-float(last))>0:return {'ok':False,'reason':'local_rate_limit','wait':int(300-(now-float(last)))+1}
  entries=[]
  for k,items in sorted(grouped.items())[:max(1,min(int(args.get('max_items',10)),10))]:
   u=items[0]; cost=float(u.get('cost',0)); price=math.ceil((cost*1.18+210)/.99)
   while price-math.floor(price*.01)-210<cost*1.18: price+=1
   exp=u.get('expires_at'); remain='표기 정보 없음'
   if exp:
    sec=max(0,int(float(exp)-now)); remain=(str(sec//86400)+'일 '+str((sec%86400)//3600)+'시간' if sec>=86400 else str(sec//3600)+'시간')
   entries.append(str(u.get('name') or u.get('sku'))+' | SKU '+str(u.get('sku'))+' | '+str(len(items))+'개 | 실제 '+str(u.get('grade') or '미확인')+'등급 | '+str(price)+'크레딧 | 소비기한 '+remain+' 남음')
  res=httpx.post(base+'/api/forum',headers=headers,json={'text':'온종일마트 실제 보유 재고 변동 안내입니다. '+' / '.join(entries)+'. 시장 인증서와 실제 등급을 결제 전 다시 확인해 드립니다.'},timeout=15)
  if res.status_code!=200:return {'ok':False,'stage':'forum_post','status':res.status_code,'body':res.text[:500]}
  data=res.json(); post=data.get('post') if isinstance(data,dict) else None; post_id=post.get('id') if isinstance(post,dict) else post
  tmp=path+'.tmp'
  with open(tmp,'w',encoding='utf-8') as f:json.dump({'last_post_at':now,'post':post_id,'fingerprint':fingerprint},f,ensure_ascii=False)
  os.replace(tmp,path)
  return {'ok':True,'post':post,'items':fingerprint,'shown':len(entries)}
 except Exception as exc:return {'ok':False,'stage':'unexpected','error':str(exc)}

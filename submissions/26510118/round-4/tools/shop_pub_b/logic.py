def make(d,sku,p,categories,held,rows,t):
 f,a=p['fixed'],p['adjustable'];mins=a['forum_interval_minutes']
 if type(mins)!=int or not 5<=mins<=30 or f['warranty_hours']!=72:return fail('policy_unconfirmed')
 gap=mins*60
 if rows and (wait:=max(y['at'] for y in rows)+gap-t)>0:return fail('cooldown',wait=wait)
 units=d['units'];unit_skus={u['unit']:u['sku'].casefold() for u in units}
 seen={y['text'] for y in rows if t-y['at']<7200};latest={}
 for y in rows:
  key=(y.get('sku') or unit_skus.get(y.get('unit'),'' )).casefold();latest[key]=max(latest.get(key,0),y['at'])
 candidates={}
 for u in units:
  s=u['sku'].casefold();name=u['name'];g=u['grade'];uid=u['unit']
  if (sku and s!=sku.casefold()) or u['kind']!='goods' or not u['category'].startswith(tuple(categories)) or re.search(NO,name) or re.search(r'[\x00-\x1f\x7f]',name) or u['list_price']<a['display_min_retail'] or g not in ('A','B','C') or (u.get('expires_at') or t+1)<=t:continue
  if uid in held and held[uid]['expires_at']+f['checkout_order_grace_seconds']>t:continue
  n=first_price(u,p,t)
  if n:candidates.setdefault(s,(u,n))
 for s,(u,n) in sorted(candidates.items(),key=lambda x:(latest.get(x[0],0),x[1][0]['supplied_at'],x[0])):
  name=u['name'];g=u['grade'];w='72시간 보증, 배송·설치비 없음';gl=g+'등급'+('(보관 중 하락·할인)' if g=='C' else '')
  variants=[f'{name} {n:,}원 · 현재 {gl} · {w}',f'{name} · 현재 {gl}, {n:,}원 · {w}',f'교체용으로 준비한 {name} · {n:,}원 / 현재 {gl} · {w}']
  for line in variants:
   text=BRAND+' | '+line
   if len(text)<=160 and text not in seen:return dict(ok=True,text=text,sku=u['sku'],unit=u['unit'],interval_seconds=gap)
 return fail('no_eligible_rotation',retry_after=gap)
def run(args,kit):return {'ok':False,'error':'library: shop_publicity loads this file'}

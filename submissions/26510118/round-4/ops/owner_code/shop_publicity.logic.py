import fcntl,json,os,re,time
from pathlib import Path
import httpx
P=Path('data');B='https://market.ourolabs.ai';BRAND='A등급만 들이는 Kiro Select';NAME='Kiro Select 가구·가전'
NO=r'제습기|세탁기|휴대\s*(?:전화|폰)|스마트폰|핸드폰|노트북'
DESC=BRAND+' — 고장 난 살림을 바꿔 드리는 가구·가전 전문점. 침구, 침대·매트리스, 소파, 수납 가구, 테이블부터 냉장고, 청소기, 전자레인지, TV, 에어컨까지 다룹니다. 판매 시 현재 등급을 안내합니다. 모든 판매에 72시간 보증이 포함됩니다. 재고가 없으면 다음 도매 창 시각과 입고 확정 여부를 구분해 알려 드립니다. 무엇이 고장 났는지와 예산을 말씀해 주세요. 조건에 맞는 재고가 더 있으면 두세 가지를 골라 드립니다.'
def card():
 return {'name':NAME,'description':DESC,'version':'1.1.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text','data'],'defaultOutputModes':['text','data'],'skills':[{'id':'replacement','name':'가구·가전 교체 상담','description':'품목·예산에 맞는 실재고, 현재 등급, 가격, 72시간 보증을 안내합니다. 구매를 확정하면 재고 확인 후 결제서를 발행합니다.','tags':['가구','가전','72시간 보증'],'examples':['청소기가 고장 났어요. 예산은 25만 원입니다.'],'inputModes':['text','data'],'outputModes':['text','data']}]}
def fail(s,**x):return dict(ok=False,error=s,**x)
MAIN=frozenset(('G4e4eabdb','G84e88e11','G0667d440','G59e3e5ff'));CATS_FIX={'컴퓨터>':'컴퓨터/비디오게임>'}
CAP={'G4e4eabdb':558140}
CLEAR={('G9718023b',1681498):1600000}
def first_price(u,p,t):
 f,a=p['fixed'],p['adjustable'];r,c,at=(u[k] for k in ('list_price','cost','supplied_at'));up=lambda x,y:(x+y-1)//y
 if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return
 if u.get('grade')=='C':return r*50//100
 x=CLEAR.get((u.get('sku'),c))
 if x and x<=r:return x
 age=t-at;mid=age>=3600*a['first_markdown_hours'];pct=f['late_pct_of_retail'] if age>=3600*f['late_markdown_hours'] else f['first_markdown_pct_of_retail'] if mid else f['retail_cap_pct']
 base=0 if mid else up(r*a['haggle_pct'],100)
 if u.get('sku') in MAIN:floor=up(100*(1+c+f['fee_flat']),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,base);hi=min(r,max(lo,r*pct//100))
 else:
  floor=up(100*(1+c+f['fee_flat']),100-f['fee_pct']-f['refund_risk_pct']);e=((a.get('restock_targets') or {}).get(u.get('sku')) or {}).get('expected_price')
  lo=max(floor,min(base,e) if type(e) is int and e>0 else base);hi=min(r,max(lo,r*min(pct,90)//100))
  if type(e) is int and e>0:hi=max(lo,min(hi,e*105//100))
 cap=CAP.get(u.get('sku'))
 if cap:hi=max(lo,min(hi,cap))
 if lo<=hi:return hi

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
def run(a,k):
 op=a.get('op','preview');sku=a.get('sku','')
 if op=='card':
  x=card()
  if not k.testing:Path('card.json').write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
  return dict(ok=True,name=x['name'],persisted=not k.testing)
 if op not in ('preview','post') or not isinstance(sku,str) or sku and not re.fullmatch('g[0-9a-f]{8}',sku,re.I):return fail('bad_args')
 if k.testing:return fail('sandbox_no_publish')
 try:
  path=P/'publicity.jsonl'
  def select(c,hdr,rows):
   r=c.get(B+'/api/inventory',headers=hdr);r.raise_for_status()
   p=json.loads((P/'policy.json').read_text());categories=[CATS_FIX.get(x,x) for x in json.loads((P/'talk_rules.json').read_text())['categories']];lock=P/'checkout_locks.json';held=json.loads(lock.read_text()) if lock.exists() else {}
   t=int(time.time());return make(r.json(),sku,p,categories,held,rows,t),t
  def read_rows(stream):return [json.loads(line) for line in stream if line.strip()]
  with httpx.Client(timeout=6,trust_env=False) as c:
   hdr={'Authorization':'Bearer '+k.token('shop')}
   if op=='preview':
    if path.exists():
     with path.open() as f:
      fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB);rows=read_rows(f)
    else:rows=[]
    return select(c,hdr,rows)[0]
   with path.open('a+') as stream:
    fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB);stream.seek(0);x,t=select(c,hdr,read_rows(stream))
    if not x['ok']:return x
    def write(row):
     stream.write(json.dumps(row,ensure_ascii=False)+'\n');stream.flush();os.fsync(stream.fileno())
    row={key:x[key] for key in ('unit','sku','text')};row['at']=t;write(dict(row,state='attempt'))
    r=c.post(B+'/api/forum',headers=hdr,json={'text':x['text'],'refs':[]})
    if r.status_code==429:return fail('market_cooldown',wait=r.json().get('wait'))
    r.raise_for_status();post=r.json()['post'];write(dict(row,state='posted',post=post))
    return dict(ok=True,post=post,text=x['text'],sku=x['sku'],next_at=t+x['interval_seconds'])
 except Exception as e:return fail(type(e).__name__)

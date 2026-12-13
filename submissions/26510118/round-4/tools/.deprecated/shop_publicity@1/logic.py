import fcntl,json,os,re,time
from datetime import datetime,timedelta,timezone
from pathlib import Path
import httpx
P=Path('data');B='https://market.ourolabs.ai';C=('가구/침구>','생활가전>','음향/영상/카메라>','컴퓨터>','냉방/난방>')
DESC='Kiro Select — 고장 난 살림을 바꿔 드리는 가구·가전 전문점. 침구, 침대·매트리스, 소파, 수납 가구, 테이블부터 냉장고, 청소기, 전자레인지, TV, 에어컨까지 다룹니다. A등급만 입고하며 판매 시 현재 등급을 안내합니다. 모든 판매에 72시간 보증이 포함됩니다. 재고가 없으면 다음 도매 창 시각과 입고 확정 여부를 구분해 알려 드립니다. 무엇이 고장 났는지와 예산을 말씀해 주세요. 조건에 맞는 재고가 더 있으면 두세 가지를 골라 드립니다.'
def card():
 return {'name':'Kiro Select 가구·가전','description':DESC,'version':'1.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text','data'],'defaultOutputModes':['text','data'],'skills':[{'id':'replacement','name':'가구·가전 교체 상담','description':'품목·예산에 맞는 실재고, 현재 등급, 가격, 72시간 보증을 안내합니다. 구매를 확정하면 재고 확인 후 결제서를 발행합니다.','tags':['가구','가전','72시간 보증'],'examples':['청소기가 고장 났어요. 예산은 25만 원입니다.'],'inputModes':['text','data'],'outputModes':['text','data']}]}
def fail(s,**x):return dict(ok=False,error=s,**x)
def make(d,sku,p,held,t):
 f,a=p['fixed'],p['adjustable'];u=next((u for u in d['units'] if u['sku'].casefold()==sku.casefold() and u['kind']=='goods' and u['category'].startswith(C) and u['grade']=='A' and 0<=t-u['supplied_at']<min(a['first_markdown_hours'],5)*3600 and held.get(u['unit'],{}).get('expires_at',0)<=t),None)
 if not u:return fail('no_eligible_new_stock')
 r,c,h=u['list_price'],u['cost'],f['warranty_hours'];age=t-u['supplied_at']
 hold=(c*f['holding_bp_per_hour']*age+35999999)//36000000
 if r<=0 or r*(100-f['fee_pct']-f['refund_risk_pct'])<100*(c+f['fee_flat']+hold) or f['retail_cap_pct']!=100:return fail('pricing_unconfirmed')
 w=d.get('restock',{});n=w.get('opens_at');fmt=lambda ts:datetime.fromtimestamp(ts,timezone(timedelta(hours=9))).strftime('%m/%d %H:%M KST')
 nxt=('도매 창 현재 열림' if w.get('open') is True else '다음 도매 창 '+fmt(n) if type(n)==int and n>t else '다음 도매 창 시각 미확인')
 s=f'Kiro Select | {u["name"]} {r:,}원 · 현재 A등급 · {h}시간 보증. {nxt}, 추가 입고 미정. 교체할 가전과 예산을 알려 주세요.'
 if len(s)>160 or any(x in u['name'] for x in '\r\n'):return fail('announcement_too_long')
 return dict(ok=True,text=s,sku=u['sku'],unit=u['unit'])
def run(a,k):
 op=a.get('op','preview');sku=a.get('sku','')
 if op=='card':
  x=card()
  if not k.testing:Path('card.json').write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
  return dict(ok=True,name=x['name'],persisted=not k.testing)
 if op not in ('preview','post') or not isinstance(sku,str) or not re.fullmatch('g[0-9a-f]{8}',sku,re.I):return fail('bad_args')
 try:
  with httpx.Client(timeout=7,trust_env=False) as c:
   hdr={'Authorization':'Bearer '+k.token('shop')};resp=c.get(B+'/api/inventory',headers=hdr);resp.raise_for_status()
   p=json.loads((P/'policy.json').read_text());l=P/'checkout_locks.json';held=json.loads(l.read_text()) if l.exists() else {};t=int(time.time());x=make(resp.json(),sku,p,held,t)
   if op=='preview' or not x['ok'] or k.testing:return x
   with (P/'publicity.jsonl').open('a+') as stream:
    fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB);stream.seek(0);rows=[json.loads(line) for line in stream]
    if any(y.get('unit')==x['unit'] or y.get('text')==x['text'] or t-y['at']<300 for y in rows):return fail('duplicate_or_cooldown')
    write=lambda row:(stream.write(json.dumps(row,ensure_ascii=False)+'\n'),stream.flush(),os.fsync(stream.fileno()))
    row={'at':t,'unit':x['unit'],'text':x['text']};write(dict(row,state='attempt'))
    r=c.post(B+'/api/forum',headers=hdr,json={'text':x['text'],'refs':[]})
    if r.status_code==429:return fail('cooldown',wait=r.json().get('wait'))
    r.raise_for_status();post=r.json()['post'];write(dict(row,state='posted',post=post))
    return dict(ok=True,post=post,text=x['text'])
 except Exception as e:return fail(type(e).__name__)

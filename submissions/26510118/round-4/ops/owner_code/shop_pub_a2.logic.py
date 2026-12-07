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
 if u.get('grade')=='C':return r*(30 if t-max(at+345600,1796619805)>=86400 else 50)//100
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
def run(args,kit):return {'ok':False,'error':'library: shop_publicity loads this file'}

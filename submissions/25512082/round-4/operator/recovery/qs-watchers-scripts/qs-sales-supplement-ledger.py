import datetime as dt
import json
from pathlib import Path
import time
import urllib.request
import collections
from runpy import run_path
ledger_tools=run_path("/tmp/qs-ledger-period-summary.py")
import sys
import re

root=Path('/home/user/student/AX')
ops=root/'ai-agent-engineering-101-round4/submissions/25512082/round-4'
sys.path.insert(0,str(ops/'runtime/v5.2'))
import market_kit as mk
tz=dt.timezone(dt.timedelta(hours=9))
slot='2026-12-03T04:00:00+09:00'
start=dt.datetime.fromisoformat('2026-12-03T02:00:00+09:00').timestamp()
end=dt.datetime.fromisoformat(slot).timestamp()
m='https://market.ourolabs.ai'; app='http://127.0.0.1:8801'
state=ops/'logs/market-report-state.json'
def get(url,payload=None,timeout=12):
 q=urllib.request.Request(url,data=json.dumps(payload).encode() if payload else None,
                headers={'Content-Type':'application/json','User-Agent':'Mozilla/5.0'})
 with urllib.request.urlopen(q,timeout=timeout) as r:return json.load(r)
def lines(p):
 if not p.exists():return []
 return [json.loads(l) for l in p.open()]
def fmt(x):
 return f'{x:,.3f}'.rstrip('0').rstrip('.') if isinstance(x,float) else f'{x:,}'
def time_label(ts):return dt.datetime.fromtimestamp(ts,tz).strftime('%H:%M')
while json.loads(state.read_text()).get('slot')!=slot:
 if time.time()>end+665:
  print('ERROR 02시 정기보고 전송 미확인',flush=True)
  break
 time.sleep(12)
print('base',json.loads(state.read_text()).get('slot'),flush=True)
c=mk.Market(m,Path('/home/user/.ax-round4-owner').read_text().strip())
b=get(m+'/api/board?round=4')
shop=next(x for x in b['shops'] if x['name']=='quick_shelf')
shop_wallet=next(x['pubkey'] for x in get(m+'/api/shops')['shops'] if x['name']=='quick_shelf')
shop_ids=set(run_path(str(ops/'ops/market_report.py'))['SHOP_IDS'])
current_url=(shop.get('card') or {}).get('url')
if current_url:shop_ids.add(current_url)
from_seq=64120
own=[]
while True:
 page=get(m+'/api/ledger?after='+str(from_seq))
 own.extend(x for x in page if x['data'].get('shop') in shop_ids)
 if page:from_seq=page[-1]['seq']
 if len(page)<500:break
period=[x for x in own if start<x['ts']<=end]
ledger_period=ledger_tools['group'](own,start,end)
settle=ledger_period['settle']
supplies=ledger_period['supply']
verified_sales=[]
tracked=json.loads((ops/'reservation-state.json').read_text()).get('units',{})
other=set()
for item in ('/tmp/ax-sales-evidence.json','/tmp/ax-sales-older-evidence.json'):
 if Path(item).exists():
  other.update(json.loads(Path(item).read_text()))
known_costs={}
for item in ('/tmp/ax-sales-evidence.json','/tmp/ax-sales-older-evidence.json'):
 if Path(item).exists():
  for u,x in json.loads(Path(item).read_text()).items():
   if x.get('quantity')==1:known_costs[u]=(x['total'],x['gas_milli']/1000)
extra=Path('/tmp/ax-reservation-audit-result.json')
if extra.exists():
 for u,x in json.loads(extra.read_text()).items():
  if x.get('gas') and x.get('inv',{}).get('cost'):
   known_costs[u]=(x['inv']['cost'],x['gas'][0]/x['gas'][1])
for q in lines(root/'quick_shelf_20261202_evening_wholesale.jsonl')+lines(root/'quick_shelf_20261202_authorized_one.jsonl'):
 if q.get('status')=='registered':known_costs[q['unit']]=(q['goods'],q['gas_actual'])
for q in lines(root/'quick_shelf_20261205_rotation_approval.jsonl')+lines(root/'quick_shelf_20261205_evening_purchase.jsonl'):
 if q.get('status')=='registered' and type(q.get('cost')) in (int,float) and type(q.get('actual_gas')) in (int,float):
  known_costs[q['unit']]=(q['cost'],q['actual_gas'])
terms=get(m+'/api/chain')
def rpc(method,h):
 return get(terms['rpc'],{'jsonrpc':'2.0','id':1,'method':method,'params':[h]}).get('result')
for event in settle:
 d=event['data']; unit=d.get('unit'); h=d.get('tx_hash'); price=d.get('amount')
 if not h or type(price) is not int:
  verified_sales.append((event,None,None,'공개 거래 세부 미확인'))
  continue
 try:
  rc=rpc('eth_getTransactionReceipt',h); tx=rpc('eth_getTransactionByHash',h)
  seller=tracked.get(unit,{})
  if (rc and rc['status']=='0x1' and tx and tx['to'].lower()==seller.get('payee','').lower()
      and tx['input'].lower() in ({seller.get('digest')} | set(seller.get('digests',[])))):
   paid=int(tx['value'],16)/terms['credit_wei']
   expect=price-price*terms['market_fee_bps']//10000-terms['network_fee_credits']//2
   if paid!=expect:raise ValueError('received amount differs')
   k=known_costs.get(unit)
   net=paid-k[0]-k[1] if k else None
   verified_sales.append((event,paid,net,'체인 대조 완료'))
  else:raise ValueError('receipt or signed digest differs')
 except (ValueError,KeyError,OSError,AttributeError):
  verified_sales.append((event,None,None,'입금 검사 미확정'))
purchase_local=lines(root/'quick_shelf_20261205_rotation_approval.jsonl')+lines(root/'quick_shelf_20261205_evening_purchase.jsonl')
d=[x for x in purchase_local if x.get('at') and start<dt.datetime.fromisoformat(x['at']).timestamp()<=end]
windows={x['window'] for x in d if x['status'] in ('window_open','window_scheduled','rejected','rejected_grade','broadcast_pending')}
quoted=[x for x in d if x['status'] in ('rejected','rejected_grade')]
registered={x.get('tx'):x for x in purchase_local if x['status']=='registered'}
valid_quotes=len(quoted)+sum(x['status']=='broadcast_pending' for x in d)
purchase_cost={}
for event in supplies:
 data=event['data']; h=data.get('tx_hash')
 if not h:continue
 try:
  purchase_cost[event['seq']]=ledger_tools['amounts'](event,rpc('eth_getTransactionReceipt',h),rpc('eth_getTransactionByHash',h),shop_wallet,terms['credit_wei'])
 except (OSError,ValueError,KeyError,TypeError):continue

r=[x for x in lines(ops/'logs/react.jsonl') if start<x.get('ts',0)<=end]
issued=[]
for x in r:
 if x.get('action') not in ('checkout_offer','expiry_discount','expiry_exception'):continue
 try: p=json.loads(x.get('observation') or '{}').get('result')
 except (ValueError,TypeError):continue
 if isinstance(p,dict) and p.get('checkout_jwt'):issued.append(x['ts'])
t=[x for x in lines(ops/'logs/talk.jsonl') if start<x.get('ts',0)<=end and x.get('from') and x.get('from')!='quick_shelf 운영점검']
timeouts=sum((x.get('reply') or '').startswith('잠시 바빠서') for x in t)
missing=sum(not (x.get('reply') or '').startswith('잠시 바빠서') and bool(re.search('재고가 없|보유.*없|규격.*없|재고는 없|예약',x.get('reply') or '')) for x in t)
candidate_summary={}
for x in quoted:
 row=candidate_summary.setdefault(x.get('name',x.get('sku','품목 미확인')),[0,None])
 row[0]+=1
 n=x.get('product_margin')
 if n is not None and (row[1] is None or n>row[1]):row[1]=n
qsummary=', '.join(f'{k} {count}건'+(f'·최고 {fmt(best)}' if best is not None else '') for k,(count,best) in candidate_summary.items())
new_profit=sum(net for _,_,net,_ in verified_sales if net is not None)
unpriced=sum(net is None for _,_,net,_ in verified_sales)
new_storage=sum(e['data'].get('storage',0)+e['data'].get('fees',0) for e in supplies)
expiry=[e['seq'] for e in period if e['kind']=='expire']
total_realized=round(-149375.918+new_profit-new_storage,3)
sale_summary='; '.join(
 f"#{e['seq']} 판매 {e['data'].get('amount','?')}·실입금 {fmt(paid) if paid is not None else '미검증'}·상품 실현 {fmt(round(net,3)) if net is not None else '비용 미대조'}"
 for e,paid,net,_ in verified_sales
) or '없음'
purchase_line='; '.join(
 f"#{e['seq']} {registered.get(e['data'].get('tx_hash'),{}).get('name',e['data'].get('sku','상품 미확인'))} · 원장 {fmt(e['data']['total'])} · 실제 지출 {fmt(float(purchase_cost[e['seq']])) if purchase_cost.get(e['seq']) is not None else '체인 대조 필요'}"
 for e in supplies
) or '매입 없음'
agreed,invoice_count,delivered_count=ledger_tools['stage_counts'](r)
funds=sum(paid for _,paid,_,_ in verified_sales if paid is not None)
pending_state=json.loads((ops/'reservation-state.json').read_text())
pending=[]
for label,value in pending_state.get('alerts',{}).items():
 if label.startswith('payment:'):
  item=re.search(r'확정 입금 ([\d,.]+)크레딧',value)
  if item:pending.append(float(item.group(1).replace(',','')))
pending_status='조회 불확실' if pending_state.get('alerts',{}).get('chain') else f'{len(pending)}건·{fmt(sum(pending))}크레딧'
period_note='이번 보고 시점의 미정산 확정 입금 '+pending_status

import statistics
spans=[]
for i,x in enumerate(r):
 if x.get('action')!='reply' or x.get('observation')!='sent' or not any(
      abs(e['ts']-x['ts'])<2 and e['reply']==x.get('args',{}).get('text') for e in t):continue
 j=i
 while j and r[j-1]['action'] not in ('sleep','reply') and r[j]['ts']-r[j-1]['ts']<=30:j-=1
 spans.append(x['ts']-r[j]['ts'])
timing=f'{statistics.mean(spans):.1f}초 / {statistics.median(spans):.1f}초' if spans else '미확인'
quote_rows='; '.join(f"{q.get('name',q.get('sku','상품 미확인'))} {q.get('grade','?')} {fmt(q.get('goods',q.get('cost',0)))} ({', '.join(q.get('reasons',['견적 등급 불일치'] if q.get('status')=='rejected_grade' else []))})" for q in quoted) or '해당 없음'
issued_pct=f'{len(issued)/len(t):.1%}' if t else '산출 대상 없음'
settle_pct=f'{len(settle)/len(issued):.1%}' if issued and len(settle)<=len(issued) else '동일 결제서 대조 필요' if issued or settle else '산출 대상 없음'
timeout_pct=f'{timeouts/len(t):.1%}' if t else '산출 대상 없음'
cumulative=fmt(total_realized) if not unpriced and not expiry else '추가 거래 비용·만료 대조 필요'
model_times=[]
for line in (ops/'logs/agent-kit.log').read_text().splitlines()[-1500:]:
 if 'model call failed' in line and re.match(r'\d{2}:\d{2}:\d{2}',line):
  model_times.append(dt.datetime.fromisoformat(dt.datetime.fromtimestamp(end,tz).date().isoformat()+'T'+line[:8]+'+09:00').timestamp())
types=collections.Counter()
for e in t:
 if not (e.get('reply') or '').startswith('잠시 바빠서'):continue
 window=[x for x in r if e['ts']-81<=x['ts']<=e['ts']]
 observed=any(x['action']=='customer_catalog' and 'inventory_ms' in (x.get('observation') or '')
  and j+1<len(window) and window[j+1]['action']=='sleep' for j,x in enumerate(window))
 model=any(e['ts']-81<=ts<=e['ts'] for ts in model_times)
 types['Seller 대기 전환' if observed and not model else '시장 모델 오류 동반' if model and not observed else '추가 대조 필요']+=1
cause=', '.join(f'{k} {v}건' for k,v in types.items()) or '없음'
message=f'''12/03 04:00 KST quick_shelf 거래 보충보고 (02–04시)
• 승인 창 대응 {len(windows)}회, 실제 견적 {valid_quotes}건, 매입 {len(supplies)}건. {purchase_line}. 거절 견적 {quote_rows}.
• 구매 조건 합의 확인 {agreed}건, 결제서 발급 {invoice_count}건, 정상 전달 {delivered_count}건.
• 실제 정산 {len(settle)}건, 검증된 정산 입금 {sum(paid is not None for _,paid,_,_ in verified_sales)}건·회수 {fmt(funds)}크레딧. {sale_summary}. 검증된 상품 실현 순이익 {fmt(new_profit)}, 신규 청구 기존 비용 {fmt(new_storage)}. {period_note}.
• 실고객 A2A {len(t)}건, 80초 초과 {timeouts}건({timeout_pct}), 결제서 {len(issued)}건 (문의 대비 {issued_pct}; 발급 대비 정산 {settle_pct}). 첫 기록 동작부터 실제 전달 평균 / 중앙값 {timing}, 수신 시각은 기존 로그에서 확인 불가.
• 누적 실현손익 {cumulative}크레딧, 마켓 {shop['rank']}위(02시 20위). 이 기간 만료 {expiry or '없음'}. 원장 정산·지갑 수취 교차 검증.
• 응답 전달 {sum(bool(x.get("reply")) for x in t)-timeouts}건. 답변 없이 시간초과된 요청 {timeouts}건. 시간초과 원인별 로그 대조 {cause}. 신규 매입 승인 없음.
'''
reservation_summary=run_path(str(ops/"ops/reservation_report.py"))["reservation_summary"]
message += reservation_summary(ops,root,dt.datetime.fromtimestamp(end,tz))+"\n"
print(message,flush=True)
out=root/'quick_shelf_20261203_0400_sales_supplement.md'
out.write_text(message,encoding='utf-8')
who='04시 거래 보충보고'
def delivered():
 return any(x.get('who')==who and x.get('text')==message.strip() for x in get(app+'/api/state')['chat'])
if not delivered():
 try:get(app+'/api/chat',{'user':who,'text':message},timeout=35)
 except (OSError,ValueError):pass
if not delivered():raise RuntimeError('supplement delivery not verified')
print('SUPPLEMENT DELIVERED',flush=True)

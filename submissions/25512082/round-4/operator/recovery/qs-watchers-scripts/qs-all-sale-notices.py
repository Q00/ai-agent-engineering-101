import json,os,time,urllib.request,signal
from pathlib import Path
root=Path('/home/user/student/AX')
state=root/'quick_shelf_all_sale_notice_state.json'
ops=root/'ai-agent-engineering-101-round4/submissions/25512082/round-4'
market='https://market.ourolabs.ai'
app='http://127.0.0.1:8801'
def get(url,payload=None,timeout=12):
 data=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None
 q=urllib.request.Request(url,data=data,headers={'Content-Type':'application/json','User-Agent':'Mozilla/5.0'})
 with urllib.request.urlopen(q,timeout=timeout) as r:return json.load(r)
def write(data):
 tmp=state.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False)+'\n');tmp.replace(state)
saved=json.loads(state.read_text()) if state.exists() else {'cursor':63330,'delivered':[]}
shop=next(x for x in get(market+'/api/shops')['shops'] if x['name']=='quick_shelf')
aliases={'quick_shelf',shop['url']}
wallet=shop['pubkey'].lower()
terms=get(market+'/api/chain')
def rpc(method,h):
 return get(terms['rpc'],{'jsonrpc':'2.0','id':1,'method':method,'params':[h]}).get('result')
def receipt(d):
 h=d.get('tx_hash')
 if not h:return '지갑 입금 개별 확인 불가'
 try:
  tx=rpc('eth_getTransactionByHash',h); rc=rpc('eth_getTransactionReceipt',h)
  price=d['amount']; expect=price-price*terms['market_fee_bps']//10000-terms['network_fee_credits']//2
  if rc and rc.get('status')=='0x1' and tx and (tx.get('to') or '').lower()==wallet and int(tx['value'],16)==expect*terms['credit_wei']:
   return f'지갑 실입금 {expect:,}크레딧 확인'
 except (OSError,ValueError,TypeError,KeyError):pass
 return '지갑 입금 검증 미완료'
def deliver(event):
 d=event['data']; seq=event['seq']; label=d.get('name') or d.get('sku') or d.get('item') or '상품 정보 비공개'
 price=f' · 판매가 {d["amount"]:,}크레딧' if isinstance(d.get('amount'),int) else ''
 grade=f' {d["grade"]}등급' if d.get('grade') else ''
 who='quick_shelf 정산 알림'
 message=f'공식 원장 #{seq} · {label}{grade}{price} · {receipt(d)}'
 def sent():
  return any(x.get('who')==who and x.get('text','').startswith(f'공식 원장 #{seq} ·') for x in get(app+'/api/state')['chat'])
 if not sent():
  try:get(app+'/api/chat',{'user':who,'text':message},timeout=35)
  except OSError:pass
 return sent()
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:a=(p/'cmdline').read_bytes().split(b'\0')
 except OSError:continue
 if a[:3]==[b'python3',b'-u',b'/tmp/qs-kimchi-c-sale-notice.py']:
  os.kill(int(p.name),signal.SIGTERM)
print('감시 시작',saved['cursor'],flush=True)
while True:
 try:
  while True:
   page=get(market+'/api/ledger?after='+str(saved['cursor']))
   for e in page:
    if e['kind']=='settle' and e['data'].get('shop') in aliases and e['seq'] not in saved['delivered']:
     if not deliver(e):raise ValueError('notification not verified')
     saved['delivered'].append(e['seq']); saved['cursor']=e['seq'];write(saved)
    saved['cursor']=e['seq']
   write(saved)
   if len(page)<500:break
 except (OSError,ValueError,KeyError,TypeError) as e:
  print(type(e).__name__,flush=True)
 time.sleep(60)

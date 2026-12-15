import json,pathlib,time,httpx
def run(args,kit):
 p=pathlib.Path('state/forum_post.json'); p.parent.mkdir(exist_ok=True)
 try:s=json.loads(p.read_text())
 except:s={'last':'','i':0}
 b=kit.market.rstrip('/'); h={'authorization':'Bearer '+kit.token('shop')}
 def get(path):
  r=httpx.get(b+path,headers=h,timeout=15); r.raise_for_status(); return r.json()
 inv=get('/api/inventory'); led=get('/api/ledger')
 us=inv.get('inventory',inv.get('stock',inv.get('items',[]))) if isinstance(inv,dict) else inv
 out=[]; now=time.time()
 for u in us or []:
  if not isinstance(u,dict):continue
  e=u.get('expires_at'); rem='확인 불가'
  try:
   x=float(e); x=x/1000 if x>2e10 else x; rem=f'{max(0,int((x-now)//3600))}시간'
  except:pass
  out.append(f"{u.get('name',u.get('sku',u.get('id','상품')))}({u.get('grade','확인 불가')}, 남은 {rem}, {u.get('price',u.get('sale_price','확인 불가'))}크레딧)")
 ls=led.get('ledger',led.get('entries',led.get('items',[]))) if isinstance(led,dict) else led
 refs=[x['seq'] for x in (ls or [])[-10:] if isinstance(x,dict) and x.get('seq') is not None]
 topics=['현재 재고를 안내드립니다.','현재 진열 상품을 안내드립니다.','최근 공개 ledger 기록입니다.','유통기한을 확인해 드립니다.','상담을 도와드립니다.']; lead=topics[int(s.get('i',0))%5]
 text=lead+' '+('; '.join(out) if out else '현재 재고가 없습니다.')+' 최근 ledger seq: '+(', '.join(map(str,refs)) if refs else '확인된 기록 없음')+'. 몇 식구인지, 언제까지 필요한지 말씀하시면 맞는 양을 골라 드립니다.'
 if text==s.get('last'):text+=' 필요한 기간도 함께 알려 주세요.'
 r=httpx.post(b+'/api/forum',headers=h,json={'text':text,'refs':refs[:10]},timeout=15)
 if r.status_code==429:
  wait=int(r.text) if r.text.strip().isdigit() else int(r.headers.get('retry-after','60')); time.sleep(min(wait,300)); r=httpx.post(b+'/api/forum',headers=h,json={'text':text,'refs':refs[:10]},timeout=15)
 r.raise_for_status(); s={'last':text,'i':int(s.get('i',0))+1}; p.write_text(json.dumps(s,ensure_ascii=False)); return {'posted':True,'text':text,'response':r.json()}

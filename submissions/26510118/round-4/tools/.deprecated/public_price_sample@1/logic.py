import httpx,re
ORIGIN='https://market.ourolabs.ai'
END='/.well-known/agent-card.json'
def norm(v):
 return v.rstrip('/').removesuffix(END).rstrip('/') if isinstance(v,str) else ''
def summarize(skus,ledger,listing,own,round_id):
 if not isinstance(ledger,list) or not isinstance(listing,dict) or not isinstance(listing.get('shops'),list):raise ValueError()
 out={s:{'other_stock':0,'other_stock_shops':0,'public_sale_count':0,'latest_public_sales':[]} for s in skus}
 for shop in listing['shops']:
  if not isinstance(shop,dict):continue
  u=norm(shop.get('url'));stock=shop.get('stock')
  if not u or u==own or not isinstance(stock,dict):continue
  for sku in skus:
   n=stock.get(sku)
   if type(n) is int and n>0:out[sku]['other_stock']+=n;out[sku]['other_stock_shops']+=1
 seqs=[];settles=sealed=stock_unknown=0
 for shop in listing['shops']:
  if not isinstance(shop,dict) or not isinstance(shop.get('stock'),dict):stock_unknown+=1
 seen=set()
 for row in ledger:
  if not isinstance(row,dict) or type(row.get('seq')) is not int:raise ValueError()
  seq=row['seq'];seqs.append(seq)
  if seq in seen:continue
  seen.add(seq)
  if row.get('kind')!='settle' or round_id is not None and row.get('round')!=round_id:continue
  d=row.get('data')
  if not isinstance(d,dict):continue
  u=norm(d.get('shop'))
  if not u or u==own:continue
  settles+=1
  if 'sealed' in d:sealed+=1;continue
  sku=d.get('sku') if d.get('sku') is not None else d.get('item');n=d.get('amount')
  if not isinstance(sku,str) or sku not in out or type(n) is not int or n<1:continue
  out[sku]['public_sale_count']+=1
  x={'seq':seq,'ts':row.get('ts'),'amount':n};out[sku]['latest_public_sales'].append(x)
 for v in out.values():v['latest_public_sales']=sorted(v['latest_public_sales'],key=lambda x:x['seq'],reverse=True)[:8]
 return {'ok':True,'items':out,'ledger_rows':len(seqs),'first_seq':min(seqs,default=None),'last_seq':max(seqs,default=None),'other_settlements':settles,'sealed_skipped':sealed,'stock_unknown_shops':stock_unknown,'stock_round':listing.get('round'),'ledger_round_filter':round_id,'caveat':'현재 공개 재고는 등급·판매가 미확인. 미봉인 과거 정산만 포함하며 완전한 거래 전수가 아님.'}
def run(a,k):
 skus=a.get('skus');after=a.get('after',-1000);r=a.get('round');own=norm(k.shop_url)
 if not isinstance(skus,list) or not 1<=len(skus)<=8 or any(not isinstance(s,str) or not re.fullmatch(r'G[0-9a-f]{8}',s) for s in skus) or type(after) is not int or after< -3000 or (r is not None and (type(r) is not int or r<1)):return {'ok':False,'error':'invalid_args'}
 try:
  if k.testing:
   s='G12345678';o='https://example.test';d={'shop':o,'sku':s,'amount':123,'buyer':'private'}
   listing={'shops':[{'url':o,'stock':{s:2}},{'url':own+END,'stock':{s:15}}]}
   ledger=[{'kind':'settle','seq':i,'round':4,'data':x} for i,x in enumerate([d,dict(d,sealed='hidden'),dict(d,shop=own),dict(d,sku='G00000000')],10)]
  else:
   with httpx.Client(timeout=6,follow_redirects=False) as c:
    resp=c.get(ORIGIN+'/api/shops');resp.raise_for_status();listing=resp.json()
    resp=c.get(ORIGIN+'/api/ledger',params={'after':after});resp.raise_for_status();ledger=resp.json()
  return summarize(dict.fromkeys(skus),ledger,listing,own,r)
 except (httpx.HTTPError,TypeError,ValueError,KeyError):return {'ok':False,'error':'public_data_unverified'}
import httpx,re
ORIGIN='https://market.ourolabs.ai'
END='/.well-known/agent-card.json'
def norm(v):
 return v.rstrip('/').removesuffix(END).rstrip('/') if isinstance(v,str) else ''
def summarize(skus,ledger,listing,own,round_id):
 if not isinstance(ledger,list) or not isinstance(listing.get('shops'),list):raise ValueError()
 out={s:{'other_stock':0,'other_stock_shops':0,'public_sale_count':0,'latest_public_sales':[]} for s in skus}
 unknown=0
 for shop in listing['shops']:
  if not isinstance(shop,dict) or not isinstance(shop.get('stock'),dict):unknown+=1;continue
  u=norm(shop.get('url'))
  if not u or u==own:continue
  for s in skus:
   n=shop['stock'].get(s)
   if type(n) is int and n>0:out[s]['other_stock']+=n;out[s]['other_stock_shops']+=1
 seqs=[];settles=sealed=0;seen=set()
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
  out[sku]['public_sale_count']+=1;out[sku]['latest_public_sales'].append({'seq':seq,'ts':row.get('ts'),'amount':n})
 for v in out.values():v['latest_public_sales']=sorted(v['latest_public_sales'],key=lambda x:x['seq'],reverse=True)[:8]
 return {'ok':True,'items':out,'ledger_rows':len(seqs),'first_seq':min(seqs,default=None),'last_seq':max(seqs,default=None),'other_settlements':settles,'sealed_skipped':sealed,'stock_unknown_shops':unknown,'stock_round':listing.get('round'),'ledger_round_filter':round_id,'caveat':'현재 공개 재고는 등급·판매가 미확인. 미봉인 과거 정산만 포함하며 완전한 거래 전수가 아님.'}
def evidence(skus,listing,agents,posts,owner,own):
 if not isinstance(listing.get('shops'),list) or not isinstance(agents.get('agents'),list) or not isinstance(posts,list) or listing.get('round')!=agents.get('round'):raise ValueError()
 registered={(x['name'],norm(x.get('card'))) for x in agents['agents'] if isinstance(x,dict) and x.get('owner')==owner and 'shop' in (x.get('roles') or []) and isinstance(x.get('name'),str)}
 stocks={}
 for x in listing['shops']:
  if not isinstance(x,dict) or not isinstance(x.get('name'),str):continue
  name=x['name'];u=norm(x.get('url'))
  if not u or u==own or (name,u) not in registered:continue
  st=x.get('stock');stocks[name]={s:(st.get(s,0) if type(st.get(s,0)) is int and st.get(s,0)>=0 else None) for s in skus} if isinstance(st,dict) else None
 names={n for n,u in registered}
 matched=[{'id':p['id'],'ts':p.get('ts'),'author':p['author'],'text':p['text'][:1200],'truncated':len(p['text'])>1200} for p in posts if isinstance(p,dict) and p.get('role')=='shop' and p.get('owner')==owner and isinstance(p.get('author'),str) and p['author'] in names and type(p.get('id')) is int and isinstance(p.get('text'),str)]
 return {'ok':True,'registered_shop_names':sorted(names),'live_shop_stock':stocks,'posts':sorted(matched,key=lambda p:p['id'],reverse=True)[:8],'forum_rows':len(posts),'round':listing.get('round'),'caveat':'공개 글은 판매자 주장. 현재 단면 재고는 품절 기간을 증명하지 않는다. 최신 100건 밖 게시물은 미확인.'}
def run(a,k):
 skus=a.get('skus');after=a.get('after',-1000);r=a.get('round');owner=a.get('owner');own=norm(k.shop_url)
 if not isinstance(skus,list) or not 1<=len(skus)<=8 or any(not isinstance(s,str) or not re.fullmatch(r'G[0-9a-f]{8}',s) for s in skus) or type(after) is not int or after< -3000 or (r is not None and (type(r) is not int or r<1)) or (owner is not None and (not isinstance(owner,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',owner))):return {'ok':False,'error':'invalid_args'}
 try:
  if k.testing:
   s='G12345678';o='https://example.test';d={'shop':o,'sku':s,'amount':123,'buyer':'private'}
   listing={'round':4,'shops':[{'name':'Competitor','url':o,'stock':{s:2}},{'url':own+END,'stock':{s:15}}]}
   ledger=[{'kind':'settle','seq':i,'round':4,'data':x} for i,x in enumerate([d,dict(d,sealed='hidden'),dict(d,shop=own),dict(d,sku='G00000000')],10)]
   agents={'round':4,'agents':[{'name':'Competitor','card':o+END,'owner':'rival','roles':['shop']}]}
   posts=[{'id':1,'author':'Competitor','owner':'rival','role':'shop','text':'공개 가격 123원'},{'id':2,'author':'Competitor','owner':'other','role':'shop','text':'위조'},{'id':3,'author':'Competitor','owner':'rival','role':'buyer','text':'위조'}]
  else:
   with httpx.Client(timeout=6,follow_redirects=False) as c:
    def get(path,params=None):
     resp=c.get(ORIGIN+path,params=params);resp.raise_for_status();return resp.json()
    listing=get('/api/shops')
    if owner is None:ledger=get('/api/ledger',{'after':after})
    else:agents=get('/api/agents');posts=get('/api/forum',{'role':'shop','limit':100})
  if owner is not None:return evidence(skus,listing,agents,posts,owner,own)
  return summarize(dict.fromkeys(skus),ledger,listing,own,r)
 except (httpx.HTTPError,TypeError,ValueError,KeyError,AttributeError):return {'ok':False,'error':'public_data_unverified'}
import json,time,httpx,statistics as stt
ME='kcwarni-mart'
def _ld(p,d):
 try:
  with open(p,encoding='utf-8') as f:return json.load(f)
 except Exception:return d
def _sv(p,x):
 with open(p,'w',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,separators=(',',':'))
def _rows(kit,a,seq):
 if kit.testing:return [r for r in a.get('test_rows',[]) if r['seq']>seq]
 out=[]
 for i in range(80):
  p=httpx.get(kit.market+'/api/ledger',params={'after':seq},timeout=30).json()
  out+=p
  if len(p)<500:break
  seq=p[-1]['seq']
 return out
def _scan(C,rows):
 S,U,N,R,K,P,Q=C['S'],C['U'],C['N'],C['R'],C['K'],C['P'],C['Q']
 nm=lambda u:str(u).rstrip('/').split('/shop/')[-1] if '/shop/' in str(u) else N.get(str(u).rstrip('/'),str(u))
 for r in rows:
  C['seq']=r['seq'];d=r['data'];k=r['kind']
  if r.get('round')!=4:continue
  if k=='join' and d.get('url'):N[d['url'].rstrip('/')]=d['name']
  if k not in('grant','supply','settle','expire'):continue
  sh=nm(d.get('shop')) if k=='settle' else d.get('shop');s=S.setdefault(sh,[0,0,0,0,0,0])
  if k=='grant':s[0]+=d.get('credits',0)
  elif k=='supply':
   s[3]+=d.get('total',0)+(d.get('storage') or 0)+(d.get('fees') or 0)
   c=d.get('total',0)/max(1,d.get('qty',1));p=P.setdefault(d.get('sku'),[0,0,0,0]);Q.append([r['ts'],d.get('sku'),c])
   for u in d.get('units',[]):U[u]=[sh,c];p[0]+=1;p[2]+=sh==ME
  elif k=='expire':
   s[5]+=d.get('cost',0)
   for u in d.get('units',[]):U.pop(u,None)
   for q in d.get('skus',[]):p=P.setdefault(q,[0,0,0,0]);p[1]+=1;p[3]+=sh==ME
  elif 'amount' in d:
   s[1]+=d['amount'];s[2]+=d.get('shop_fee',0);s[4]+=1;U.pop(d.get('unit'),None);K[d.get('sku')]=str(d.get('name') or '')[:16]
   R.append([r['ts'],sh,d['amount'],d.get('sku'),d.get('grade')])
def _top(L):
 r=[dict(x,rank=i+1) for i,x in enumerate(L)]
 return r[:6]+[x for x in r[6:] if x['shop']==ME]
def _asks(t,a,now):
 if t:return a.get('test_asks',[])
 out=[]
 try:
  with open('demand_log.json',encoding='utf-8') as f:
   for l in f:
    try:x=json.loads(l)
    except Exception:continue
    if x.get('time',0)>now-86400:out.append(x)
 except Exception:pass
 return out
def _unseal(kit, rows, ours, fake=None, kind=lambda r: r.get('kind')):
    """Our own sealed settles get their data back from GET /api/ledger/sealed (our shop token); kept in our_sealed.json."""
    ours = {str(u).rstrip('/') for u in ours if u}
    try:
        C = dict(fake) if fake is not None else json.load(open('our_sealed.json', encoding='utf-8'))
    except Exception:
        C = {}
    new = False
    for r in rows:
        d = r.get('data') or {}
        if kind(r) != 'settle' or not d.get('sealed') or str(d.get('shop', '')).rstrip('/') not in ours:
            continue
        k = str(r.get('seq'))
        if k not in C and fake is None:
            try:
                import httpx
                x = httpx.get(kit.market + '/api/ledger/sealed', params={'seq': r.get('seq')}, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15).json()
                x = x[0] if isinstance(x, list) and x else x
                if isinstance(x, dict) and isinstance(x.get('data'), dict):
                    C[k] = x['data']; new = True
            except Exception:
                pass
        if k in C:
            r['data'] = dict(C[k], shop=d.get('shop'), opened=True)
    if new and fake is None:
        with open('our_sealed.json', 'w', encoding='utf-8') as f:
            json.dump(C, f, ensure_ascii=False)
    return rows

RPC='https://rpc-testnet.maroo.io'
def _bal(a):
 r=httpx.post(RPC,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[a,'latest']},timeout=15).json()
 return round(int(r['result'],16)/1e15)
def _board(kit,args,t):
 """Our board rank and the credits that separate us from rank 10 and rank 1 (balances on chain)."""
 try:
  B=args['test_board'] if t else httpx.get(kit.market+'/api/board',params={'round':4},timeout=20).json()
  S=args['test_shops'] if t else httpx.get(kit.market+'/api/shops',timeout=20).json().get('shops',[])
  bal=args['test_bal'] if t else _bal
  pk={s.get('name'):s.get('pubkey') for s in S if isinstance(s,dict)}
  rk=sorted([s for s in B.get('shops',[]) if isinstance(s,dict) and isinstance(s.get('rank'),int)],key=lambda s:s['rank'])
  me=next((s for s in rk if s.get('name')==ME),None)
  if not me:return {'error':'not on the board'}
  def who(s):
   a=pk.get(s['name']);return {'name':s['name'],'rank':s['rank'],'balance':bal(a) if a else None}
  out={'rank':me['rank'],'of':len(rk),'balance':who(me)['balance'],'rank1':who(rk[0]),'rank10':who(rk[min(9,len(rk)-1)])}
  up=[s for s in rk if s['rank']<me['rank']]
  if up:out['above']=who(up[-1])
  if out['balance'] is not None and out['rank10']['balance'] is not None:out['gap10']=out['rank10']['balance']-out['balance']
  return out
 except Exception as e:
  return {'error':type(e).__name__+': '+str(e)[:120]}
def run(args,kit):
 t=kit.testing;now=args.get('test_now',time.time()) if t else time.time()
 C=json.loads(json.dumps(args.get('test_cache',{}))) if t else _ld('intel_cache.json',{})
 if 'P' not in C:C={}
 for k,v in(('seq',0),('S',{}),('U',{}),('N',{}),('R',[]),('K',{}),('P',{}),('Q',[])):C.setdefault(k,v)
 rows=_rows(kit,args,C['seq'])
 ours={u for u,n in C['N'].items() if n==ME}|{str(r['data'].get('url','')) for r in rows if r.get('kind')=='join' and r['data'].get('name')==ME}
 if kit.shop_url:ours.add(str(kit.shop_url))
 _unseal(kit,rows,ours,args.get('test_sealed') if t else None)
 _scan(C,rows)
 C['R']=[x for x in C['R'] if x[0]>now-93600];C['Q']=[x for x in C['Q'] if x[0]>now-93600]
 st={}
 for sh,c in C['U'].values():st[sh]=st.get(sh,0)+c
 fin=[]
 for k,s in C['S'].items():
  c=round(s[0]+s[1]-s[2]-s[3]);b=round(st.get(k,0));fin.append({'shop':k,'cash':c,'stock':b,'pl':c+b-round(s[0]),'sales':s[4],'expired':round(s[5])})
 fin.sort(key=lambda x:-(x['cash']+x['stock']))
 h={};g={};hr=[0]*24;mine={}
 for ts,sh,a,sku,gr in C['R']:
  if ts<=now-86400:continue
  v=h.setdefault(sh,[0,0]);v[0]+=1;v[1]+=a;hr[time.gmtime(ts+32400).tm_hour]+=1
  x=g.setdefault(sku,{'n':0,'p':[],'s':set(),'G':{}});x['n']+=1;x['p'].append(a);x['s'].add(sh);x['G'].setdefault(gr or '?',[]).append(a)
  if sh==ME:mine[sku]=mine.get(sku,0)+1
 n=sum(v[0] for v in h.values()) or 1;m=sum(v[1] for v in h.values()) or 1
 sh=sorted(({'shop':k,'n':v[0],'n_pct':round(v[0]/n,3),'amt_pct':round(v[1]/m,3)} for k,v in h.items()),key=lambda x:-x['amt_pct'])
 gp={k:dict({'all':round(stt.median(v['p']))},**{q:round(stt.median(p)) for q,p in v['G'].items() if len(p)>=3}) for k,v in g.items() if v['n']>=3}
 md={k:stt.median(v['p']) for k,v in g.items()};pz={}
 for ts,s_,a,sku,gr in C['R']:
  if ts>now-86400 and md.get(sku):z=pz.setdefault(s_,[set(),[]]);z[0].add(sku);z[1].append(a/md[sku])
 for x in sh:z=pz.get(x['shop']);x['skus']=len(z[0]) if z else 0;x['price_ratio']=round(stt.median(z[1]),2) if z else None
 dem=sorted(({'sku':k,'name':C['K'].get(k,''),'n':v['n'],'shops':len(v['s']),'med':round(stt.median(v['p'])),'grade':{q:p for q,p in gp.get(k,{}).items() if q!='all'}} for k,v in g.items()),key=lambda x:-x['n'])
 busy=[[q,hr[q]] for q in sorted(range(24),key=lambda q:-hr[q])[:4]]
 ak={};none=[]
 for x in _asks(t,args,now):
  s=str(x.get('sku'))
  if s=='none':none.append(str(x.get('text',''))[:60])
  elif s!='defer':ak[s]=ak.get(s,0)+1
 asks={'top':[{'sku':k,'name':C['K'].get(k,''),'asks':v,'our_sales':mine.get(k,0)} for k,v in sorted(ak.items(),key=lambda kv:-kv[1])[:8]],'none':len(none),'none_last':none[-3:]}
 qc={}
 for ts,k,c in C['Q']:
  if ts>now-86400:qc.setdefault(k,[]).append(c)
 def ef(k):
  p=C['P'].get(k,[0,0,0,0]);c=qc.get(k,[])
  return {'sku':k,'name':C['K'].get(k,''),'cost_med24':round(stt.median(c)) if c else None,'cost_min24':round(min(c)) if c else None,'sup':p[0],'waste':round(p[1]/p[0],2) if p[0] else None,'our_sup':p[2],'our_waste':round(p[3]/p[2],2) if p[2] else None}
 sup=[ef(x['sku']) for x in dem[:8]]
 bad=sorted((ef(k) for k,p in C['P'].items() if p[0]>=10 and p[1]/p[0]>=0.4),key=lambda x:-x['waste'])[:8]
 bd=_board(kit,args,t)
 out={'at':int(now),'board':bd,'fin':fin,'share24':{'sales':n if h else 0,'amount':m if h else 0,'shops':sh},'demand24':dem,'hours_kst':hr,'asks24':asks,'supply':[ef(k) for k,p in C['P'].items() if p[0]>=3],'waste_bad':bad}
 if not t:_sv('intel_cache.json',C);_sv('market_intel.json',out);_sv('grade_prices.json',gp)
 return {'ok':True,'seq':C['seq'],'board':bd,'fin':_top(fin),'share24':dict(out['share24'],shops=_top(sh)),'demand24':dem[:8],'busy_kst':busy,'asks24':asks,'supply':[{k:y[k] for k in('sku','cost_med24','cost_min24','sup','waste','our_sup','our_waste')} for y in sup],'waste_bad':[{k:y[k] for k in('sku','name','sup','waste')} for y in bad[:5]]}

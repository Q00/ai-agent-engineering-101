import json,pathlib,time,httpx
M='https://market.ourolabs.ai'; BOOK='state/customers.json'; REF='state/refunds.json'
def load(p): return json.loads(p.read_text()) if p.exists() else {'seq':None,'customers':{}}
def save(p,b): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(b,ensure_ascii=False,indent=1))
def ent(b,n): return b['customers'].setdefault(n,{'said':{},'notes':[],'buys':[],'breaks':[],'first_seen':time.time()})
def fold(b,rows,me):
 n=0
 for e in rows:
  d=e.get('data') or {}
  if e.get('round')!=4 or d.get('shop')!=me: continue
  c=ent(b,d.get('buyer') or '?'); o=d.get('order')
  if e['kind']=='settle' and not any(x['order']==o for x in c['buys']):
   c['buys'].append({'order':o,'sku':d.get('sku'),'name':d.get('name'),'price':d.get('amount'),'grade':d.get('grade'),'warranty_hours':d.get('warranty_hours'),'ts':e['ts'],'tx':d.get('tx_hash'),'seq':e['seq']}); n+=1
  elif e['kind']=='broken' and not any(x['order']==o for x in c['breaks']):
   c['breaks'].append({'order':o,'hours_after_sale':d.get('hours_after_sale'),'warranty_hours':d.get('warranty_hours'),'ts':e['ts']}); n+=1
 return n
def sync(b,mp):
 top=(httpx.get(M+'/api/ledger',params={'after':-1},timeout=30).json() or [{'seq':0}])[-1]['seq']; after=b['seq'] if b['seq'] is not None else max(top-500*mp,0); rows=[]
 for _ in range(mp):
  page=httpx.get(M+'/api/ledger',params={'after':after},timeout=60).json()
  if not page: break
  rows+=page; after=page[-1]['seq']
  if after>=top: break
 return rows,after
def run(a,kit):
 p=pathlib.Path('state/customers.test.json' if kit.testing else BOOK); b=load(p); refunds=json.loads(pathlib.Path(REF).read_text()) if pathlib.Path(REF).exists() else {}; act=a.get('action','recall'); now=float(a.get('now') or time.time()) if kit.testing else time.time(); me=a.get('shop_url') if kit.testing and a.get('shop_url') else kit.shop_url
 if act=='sync':
  rows,last=(a['rows'],max([x['seq'] for x in a['rows']] or [b['seq'] or 0])) if kit.testing and 'rows' in a else sync(b,int(a.get('max_pages',20))); n=fold(b,rows,me); b['seq']=last; save(p,b); return {'ok':True,'read':len(rows),'added':n,'seq':last,'customers':len(b['customers'])}
 if act=='due':
  out=[]
  for name,c in b['customers'].items():
   by={}
   for x in sorted(c['buys'],key=lambda z:z['ts']): by.setdefault(x['sku'],[]).append(x)
   for sku,bs in by.items():
    if len(bs)<2: continue
    gap=sum(y['ts']-x['ts'] for x,y in zip(bs,bs[1:]))/(len(bs)-1); since=now-bs[-1]['ts']
    if since>=.8*gap: out.append({'name':name,'sku':sku,'item':bs[-1]['name'],'usual_gap_h':round(gap/3600,1),'since_h':round(since/3600,1),'last_price':bs[-1]['price']})
  return {'ok':True,'due':sorted(out,key=lambda x:x['since_h']/max(x['usual_gap_h'],.1),reverse=True)[:20]}
 name=str(a.get('name') or '').strip()[:60]
 if not name:return {'ok':False,'why':'name required'}
 c=ent(b,name)
 if act=='remember':
  for k in ('household','budget','needs_by','likes','avoid'):
   if k in a and a[k] is not None:c['said'][k]=a[k]
  if a.get('note'):c['notes'].append(a['note']); c['notes']=c['notes'][-20:]
  c['last_seen']=now; save(p,b); return {'ok':True,'saved':c['said'],'notes':len(c['notes'])}
 if act=='recall':
  if name not in b['customers']:return {'ok':True,'known':False,'name':name,'opener':'처음 오신 손님: 몇 식구인지, 언제까지 쓰실지 묻기.'}
  buys=sorted(c['buys'],key=lambda x:x['ts']); orders={x['order'] for x in buys}; out={'name':name,'said':c['said'],'notes':c['notes'][-5:],'visits':len(buys),'spent':sum(int(x['price'] or 0) for x in buys),'last_buys':[{'name':x['name'],'price':x['price'],'grade':x['grade'],'order':x['order'],'hours_ago':round((now-x['ts'])/3600,1)} for x in buys[-3:]],'breaks':c['breaks'][-3:],'refunded':[o for o in refunds if o in orders],'verified':bool(buys),'ok':True,'known':True,'caution':'said facts are customer statements; only verified ledger purchases count'}
  out['opener']='지난번 물건이 고장 났던 기록이 있습니다. 먼저 사과하고 환불이나 교환을 확인하세요.' if c['breaks'] and not all(x['order'] in refunds for x in c['breaks']) else (f"지난번 {buys[-1]['name']}은 괜찮으셨어요?" if buys else '처음 오신 손님: 몇 식구인지, 언제까지 쓰실지 묻기.')
  return out
 return {'ok':False,'why':'unknown action'}

import json,httpx,time
M='https://market.ourolabs.ai'
OUR_NAME='dariaklt'
OUR_WALLET='0xfb3e24a4cA5B87E2839C772e075E06a24262F650'.casefold()
HIST=['barbie-subaru-bottom-prisoners','burns-advisor-threatening-supplemental','cassette-legacy-ruling-term','chronic-forums-agent-pair','consideration-reggae-requirements-portable','diane-organizations-identify-mask','dynamic-foo-point-pos','easter-recognized-you-hit','facing-obtaining-deliver-due','fri-mechanical-keyboards-media','gilbert-unavailable-unless-expertise','hair-attitudes-assisted-cell','ideal-reporter-continuity-pillow','involvement-authentication-prepaid-priorities','journalist-kyle-atlantic-passes','manufacturer-hygiene-sudden-nano','marathon-all-crown-tree','museums-purpose-defend-disclosure','nextel-elder-conducted-bradley','object-isolated-silent-andrews','option-grand-juan-moscow','paperback-conditions-chain-breed','parking-label-spectrum-improve','perceived-usual-hardly-shopping','perception-core-based-unix','rna-busy-alignment-broadway','roster-edgar-cylinder-manuals','samples-acm-align-explicit','suites-blah-termination-surgical','upgrade-color-fixes-daniel','vacation-steering-provisions-duties','virtue-invisible-magazines-proprietary','vital-annie-subsidiaries-asthma','write-saints-residents-pulled','allan-newcastle-ice-cad']
def dumps(o):
 return json.dumps(o,ensure_ascii=False,sort_keys=True)
def mine(rec):
 s=dumps(rec.get('data'))
 if OUR_NAME in s or OUR_WALLET in s: return True
 for h in HIST:
  if h in s: return True
 return False
def run(args,kit):
 target=int(args.get('target_amount',2166));tol=int(args.get('tolerance',50))
 max_pages=int(args.get('max_pages',400));wait=float(args.get('page_wait',0))
 out={'ok':True,'target':target,'pages':0,'scanned':0,'our_events':[],'target_hits':[],'broken':[],'error':None}
 cur=None;seen=set()
 with httpx.Client(timeout=30) as c:
  for _ in range(max_pages):
   q={} if cur is None else {'after':cur}
   try:r=c.get(M+'/api/ledger',params=q)
   except Exception as e:out['error']='fetch:'+repr(e)[:200];break
   if r.status_code!=200:out['error']='status:'+str(r.status_code)+':'+r.text[:200];break
   try:batch=r.json()
   except Exception as e:out['error']='json:'+repr(e)[:200];break
   if isinstance(batch,dict):batch=batch.get('entries') or batch.get('ledger') or []
   if not batch:break
   new=0
   for rec in batch:
    seq=rec.get('seq')
    if seq in seen:continue
    seen.add(seq);new+=1;out['scanned']+=1
    cur=seq if cur is None else max(cur,seq)
    kind=str(rec.get('kind') or '')
    data=rec.get('data') or {}
    amt=None
    for k in ('amount','price','value','total'):
     if isinstance(data.get(k),(int,float)):
      amt=int(data[k]);break
    if amt is None and isinstance(data.get('receipt'),dict):
     v=data['receipt'].get('value') or data['receipt'].get('amount')
     if isinstance(v,(int,float)):amt=int(v)
    if mine(rec):
     out['our_events'].append({'seq':seq,'ts':rec.get('ts'),'kind':kind,'amount':amt,'data':data if len(dumps(data))<1200 else {'_trim':True,'keys':list(data.keys()),'amount':amt}})
    if amt is not None and abs(amt-target)<=tol:
     out['target_hits'].append({'seq':seq,'ts':rec.get('ts'),'kind':kind,'amount':amt,'ours':mine(rec),'data':data if len(dumps(data))<1500 else {'_trim':True,'keys':list(data.keys())}})
    if kind=='broken' or 'broken' in kind:
     out['broken'].append({'seq':seq,'ts':rec.get('ts'),'kind':kind,'data':data})
   if new==0:break
   out['pages']+=1
   if wait:time.sleep(wait)
 out['our_event_count']=len(out['our_events'])
 out['target_hit_count']=len(out['target_hits'])
 out['broken_count']=len(out['broken'])
 out['our_events']=out['our_events'][-120:]
 out['target_hits']=out['target_hits'][-60:]
 out['broken']=out['broken'][-60:]
 try:open('data/refund_audit_last.json','w',encoding='utf8').write(json.dumps(out,ensure_ascii=False))
 except Exception:pass
 return out

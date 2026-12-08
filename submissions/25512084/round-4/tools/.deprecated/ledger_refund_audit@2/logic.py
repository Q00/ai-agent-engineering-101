import json,httpx
M='https://market.ourolabs.ai'
OUR_NAME='dariaklt'
OUR_WALLET='0xfb3e24a4cA5B87E2839C772e075E06a24262F650'.casefold()
HIST=['barbie-subaru-bottom-prisoners','burns-advisor-threatening-supplemental','cassette-legacy-ruling-term','chronic-forums-agent-pair','consideration-reggae-requirements-portable','diane-organizations-identify-mask','dynamic-foo-point-pos','easter-recognized-you-hit','facing-obtaining-deliver-due','fri-mechanical-keyboards-media','gilbert-unavailable-unless-expertise','hair-attitudes-assisted-cell','ideal-reporter-continuity-pillow','involvement-authentication-prepaid-priorities','journalist-kyle-atlantic-passes','manufacturer-hygiene-sudden-nano','marathon-all-crown-tree','museums-purpose-defend-disclosure','nextel-elder-conducted-bradley','object-isolated-silent-andrews','option-grand-juan-moscow','paperback-conditions-chain-breed','parking-label-spectrum-improve','perceived-usual-hardly-shopping','perception-core-based-unix','rna-busy-alignment-broadway','roster-edgar-cylinder-manuals','samples-acm-align-explicit','suites-blah-termination-surgical','upgrade-color-fixes-daniel','vacation-steering-provisions-duties','virtue-invisible-magazines-proprietary','vital-annie-subsidiaries-asthma','write-saints-residents-pulled','allan-newcastle-ice-cad']
def s_(o):return json.dumps(o,ensure_ascii=False,sort_keys=True)
def mine(rec):
 s=s_(rec.get('data'))
 if OUR_NAME in s or OUR_WALLET in s:return True
 for h in HIST:
  if h in s:return True
 return False
def amt_of(d):
 for k in ('amount','price','total','value'):
  v=d.get(k)
  if isinstance(v,(int,float)):return int(v)
 r=d.get('receipt')
 if isinstance(r,dict):
  for k in ('value','amount'):
   v=r.get(k)
   if isinstance(v,(int,float)):return int(v)
 return None
def compact(rec):
 d=rec.get('data') or {}
 return {'seq':rec.get('seq'),'ts':rec.get('ts'),'kind':rec.get('kind'),'amount':amt_of(d),'shop':d.get('shop'),'buyer':d.get('buyer'),'order':d.get('order'),'item':d.get('item') or d.get('sku'),'name':d.get('name'),'grade':d.get('grade') or d.get('claim'),'unit':d.get('unit'),'ours':mine(rec)}
def run(args,kit):
 target=int(args.get('target_amount',2166));tol=int(args.get('tolerance',10))
 max_pages=int(args.get('max_pages',500))
 tok=None
 try:tok=kit.token('shop')
 except Exception:tok=None
 hdr={'authorization':'Bearer '+tok} if tok else {}
 out={'ok':True,'target':target,'tol':tol,'pages':0,'scanned':0,'sealed_ours':[],'deals':[],'broken':[],'near':[],'errors':[],'shop_token':bool(tok)}
 cur=None;seen=set();sealed_seq=[]
 with httpx.Client(timeout=30) as c:
  for _ in range(max_pages):
   q={} if cur is None else {'after':cur}
   try:r=c.get(M+'/api/ledger',params=q)
   except Exception as e:out['errors'].append('fetch:'+repr(e)[:160]);break
   if r.status_code!=200:out['errors'].append('status:'+str(r.status_code));break
   try:b=r.json()
   except Exception as e:out['errors'].append('json:'+repr(e)[:160]);break
   if isinstance(b,dict):b=b.get('entries') or b.get('ledger') or []
   if not b:break
   new=0
   for rec in b:
    seq=rec.get('seq')
    if seq in seen:continue
    seen.add(seq);new+=1;out['scanned']+=1
    cur=seq if cur is None else max(cur,seq)
    kind=str(rec.get('kind') or '');d=rec.get('data') or {}
    a=amt_of(d)
    if a is not None and abs(a-target)<=tol:out['near'].append(compact(rec))
    if 'broken' in kind:
     out['broken'].append(compact(rec))
    if kind=='settle' and ('sealed' in d):
     sealed_seq.append(seq)
    if mine(rec):
     out['deals'].append(compact(rec))
   if new==0:break
   out['pages']+=1
  opened=0
  for seq in sealed_seq[-40:]:
   if opened>=25:break
   try:r=c.get(M+'/api/ledger/sealed',params={'seq':seq},headers=hdr)
   except Exception as e:out['errors'].append('sealed_fetch:'+repr(e)[:120]);continue
   if r.status_code!=200:
    out['errors'].append('sealed_status:'+str(seq)+':'+str(r.status_code));continue
   try:arr=r.json()
   except Exception:
    out['errors'].append('sealed_json:'+str(seq));continue
   if isinstance(arr,dict):arr=arr.get('entries') or [arr]
   for e in arr:
    dd=e.get('data') or {}
    a=amt_of(dd)
    cp=compact(e);cp['sealed']=e.get('sealed')
    cp['matches_target']=bool(a is not None and abs(a-target)<=tol)
    cp['ours']=mine(e) or mine({'data':dd})
    out['sealed_ours'].append(cp);opened+=1
 out['deal_count']=len(out['deals'])
 out['broken_count']=len(out['broken'])
 out['near_count']=len(out['near'])
 out['sealed_ours_count']=len(out['sealed_ours'])
 out['target_in_sealed']=[x for x in out['sealed_ours'] if x.get('matches_target')]
 out['deals']=out['deals'][-60:];out['near']=out['near'][-40:];out['broken']=out['broken'][-40:]
 try:open('data/refund_audit_last.json','w',encoding='utf8').write(json.dumps(out,ensure_ascii=False))
 except Exception:pass
 return out

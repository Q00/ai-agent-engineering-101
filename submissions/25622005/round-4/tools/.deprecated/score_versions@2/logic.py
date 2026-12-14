import json,time,httpx,re,os,datetime

def run(a,k):
 tool=str(a.get('tool') or 'customer_handler'); hours=float(a.get('hours') or 48); now=time.time(); start=now-hours*3600
 def read(path):
  try:
   with open(path,encoding='utf8') as f:return [json.loads(x) for x in f if x.strip()]
  except:return []
 def ts(x):
  for key in ('ts','timestamp','time','created_at','at'):
   v=x.get(key)
   if isinstance(v,(float,int)):return float(v)
   if isinstance(v,str):
    try:return datetime.datetime.fromisoformat(v.replace('Z','+00:00')).timestamp()
    except:pass
  return 0
 forge=[]
 for x in read('logs/forge.jsonl'):
  if x.get('passed') is True and (x.get('tool')==tool or x.get('name')==tool):
   v=x.get('version')
   if v is not None and ts(x):forge.append((ts(x),v))
 forge=sorted(set(forge)); forge=[z for z in forge if z[0]>=start]
 if not forge:return {'tool':tool,'versions':[],'warn':['기간 내 passed 버전 기록 없음']}
 versions=[]
 for i,(lo,v) in enumerate(forge):
  hi=forge[i+1][0] if i+1<len(forge) else now
  versions.append({'version':v,'from':datetime.datetime.fromtimestamp(lo,datetime.timezone.utc).isoformat(),'to':datetime.datetime.fromtimestamp(hi,datetime.timezone.utc).isoformat(),'_lo':lo,'_hi':hi,'msgs':0,'customers':set(),'issued':0,'reissued':0,'sig_complaints':0,'no_stock':0,'non_tool':0,'settled':0,'revenue':0})
 talks=read('logs/talk.jsonl')
 for x in talks:
  t=ts(x)
  if not t:continue
  z=next((q for q in reversed(versions) if q['_lo']<=t<q['_hi']),None)
  if not z:continue
  who=str(x.get('from',''))
  if who.lower().startswith('owner'):continue
  z['msgs']+=1;z['customers'].add(who)
  rep=str(x.get('reply',''))
  if ('발급했' in rep or '발급했습니다' in rep or '결제서를 data에 보냈' in rep) and '다시' not in rep:z['issued']+=1
  if '다시' in rep and '발급' in rep:z['reissued']+=1
  txt=str(x.get('text',''))
  if any(w in txt for w in ('서명','지갑')) and any(w in txt for w in ('안 됐','거절','맞지 않','확인되지')):z['sig_complaints']+=1
  if rep.rstrip().endswith('없습니다.') or rep.rstrip().endswith('없습니다'):z['no_stock']+=1
  if x.get('by')!='tool':z['non_tool']+=1
 ledger=[]; after=0; token=k.token('shop')
 try:
  for _ in range(30):
   r=httpx.get(k.market+'/api/ledger',params={'after':after},headers={'authorization':'Bearer '+token},timeout=10);r.raise_for_status(); data=r.json(); rows=data if isinstance(data,list) else data.get('entries',data.get('ledger',[]));
   if not rows:break
   ledger.extend(rows); seq=max([int(y.get('seq',0)) for y in rows] or [after]);
   if seq<=after:break
   after=seq
   if len(rows)<100:break
 except Exception as e:return {'tool':tool,'versions':[],'warn':['ledger 조회 실패: '+str(e)[:180]]}
 for x in ledger:
  t=ts(x); d=x.get('data') or {}; shop=str(d.get('shop') or '').rstrip('/'); typ=str(x.get('kind','')).lower()
  if typ!='settle' or shop!=str(k.shop_url).rstrip('/'):continue
  z=next((q for q in versions if q['_lo']<=t<q['_hi']),None)
  if z:z['settled']+=1;z['revenue']+=int(d.get('amount',0) or 0)
 warn=[]; out=[]; prev=None
 for z in versions:
  dur=max(0,z['_hi']-z['_lo'])/3600; issued=z['issued']; settled=z['settled']; ratio=settled/issued if issued else 0
  q={key:value for key,value in z.items() if not key.startswith('_')};q['customers']=len(z['customers']);q['hours']=round(dur,3);q['settled_per_issued']=round(ratio,3) if issued else None;q['settled_per_hour']=round(settled/dur,3) if dur else 0
  if dur<1 or issued<5:q['sample_small']=True
  if issued==0 and z['msgs']>=5:warn.append({'version':z['version'],'warning':'발급 0건인데 메시지 5건 이상'})
  if prev and issued>=5 and prev['issued']>0 and ratio<=prev['ratio']/2:warn.append({'version':z['version'],'warning':'결제/발급이 직전 버전의 절반 이하'})
  out.append(q);prev={'issued':issued,'ratio':ratio}
 return {'tool':tool,'versions':out,'warn':warn}

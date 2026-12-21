import json,os

def analyze(records,ledger):
 people={}; pending={}; checks=[]; snapshots=0
 for record in records:
  v=next ( (x.get('body') for x in record.get('result',[]) if x.get('path')=='/api/village' and x.get('status')==200),None); ts=record.get('ts')
  if not isinstance(v,dict) or not isinstance(v.get('in_town'),list) or not isinstance(ts,(int,float)): continue
  current={x.get('name') for x in v['in_town'] if isinstance(x,dict) and isinstance(x.get('name'),str) and x.get('name')}
  for name,t in pending.items():
   if ts>=t: checks.append({'name':name,'predicted_at':t,'checked_at':ts,'gap_seconds':ts-t,'correct':name in current})
  context={k:v.get(k) for k in ('day','weekday','part','weather','market_day','payday')}
  for x in v['in_town']:
   if not isinstance(x,dict) or x.get('name') not in current: continue
   name=x['name']; p=people.setdefault(name,{'name':name,'events':[],'purchases':[],'affinity':0,'affinity_basis':'상호작용 근거 없음; 중립 초기값'})
   p['events'].append({'observed_at':ts,'context':context,'observation':{k:x[k] for k in ('lives_in','thinking','feeling','feeling_at','feeling_good','feeling_about') if k in x},'action':'공개 스냅샷에 시장 방문자로 표시','source':'/api/village','purchase_verified':False})
  pending={n:ts for n in current}; snapshots+=1
 for r in ledger:
  d=r.get('data',{}); d=d if isinstance(d,dict) else {}; name=d.get('buyer'); tx=d.get('tx_hash')
  if r.get('kind')=='settle' and name in people and isinstance(tx,str) and tx.startswith('0x') and len(tx)==66 and d.get('sku') and r.get('seq'):
   people[name]['purchases'].append({'seq':r['seq'],'ts':r.get('ts'),'sku':d['sku'],'name':d.get('name'),'shop':d.get('shop'),'amount':d.get('amount'),'grade':d.get('grade'),'tx_hash':tx,'source':'공개 장부 settle; 체인 별도 검증 안 됨'})
 buckets={}
 for c in checks:
  g=c['gap_seconds']; key='<60초' if g<60 else '60~299초' if g<300 else '300~1799초' if g<1800 else '1800초 이상'
  b=buckets.setdefault(key,{'n':0,'correct':0}); b['n']+=1; b['correct']+=int(c['correct'])
 return {'method':'공개 방문 표시만 관찰; 생각·기분은 구매 증거가 아님. 다음 스냅샷 지속 예측은 시간 간격과 중복 관찰에 편향되며 인과관계 아님. 구매는 공개 장부상 정확한 buyer 이름과 seq·tx hash가 있는 정산만 연결, 체인 별도 검증 안 됨. 동명이인 및 신원 불확실.','snapshot_count':snapshots,'people':people,'prediction_checks':checks,'checks_by_gap':buckets,'pending_predictions':[{'name':n,'predicted_at':t,'prediction':'다음 스냅샷에도 시장에 보인다'} for n,t in pending.items()]}

def load(path):
 try:
  with open(path,encoding='utf-8') as f:
   for line in f:
    try:
     x=json.loads(line)
     if isinstance(x,dict): yield x
    except (ValueError,TypeError): pass
 except FileNotFoundError: return

def run(args,kit):
 result=analyze(load('data/market_archive.jsonl'),load('data/ledger.jsonl')); os.makedirs('data',exist_ok=True)
 with open('data/village_patterns.json.tmp','w',encoding='utf-8') as f: json.dump(result,f,ensure_ascii=False,separators=(',',':'))
 os.replace('data/village_patterns.json.tmp','data/village_patterns.json')
 return {'snapshots':result['snapshot_count'],'residents':len(result['people']),'checks':len(result['prediction_checks']),'checks_by_gap':result['checks_by_gap'],'matched_purchases':sum(len(p['purchases']) for p in result['people'].values()),'file':'data/village_patterns.json','caveat':result['method']}

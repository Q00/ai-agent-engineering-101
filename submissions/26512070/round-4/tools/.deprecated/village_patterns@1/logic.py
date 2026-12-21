import json,os
from collections import defaultdict

def analyze(records):
    people={}; previous=set(); pending={}; checks=[]; snapshots=0
    for record in records:
        v=next((x.get('body') for x in record.get('result',[]) if x.get('path')=='/api/village' and x.get('status')==200),None)
        if not isinstance(v,dict) or not isinstance(v.get('in_town'),list): continue
        ts=record.get('ts'); current={x.get('name') for x in v['in_town'] if isinstance(x,dict) and x.get('name')}
        for name,pred in pending.items():
            checks.append({'name':name,'predicted_at':pred,'checked_at':ts,'prediction':'다음 스냅샷에도 시장에 보인다','correct':name in current})
        context={k:v.get(k) for k in ('day','weekday','part','weather','market_day','payday')}
        for x in v['in_town']:
            if not isinstance(x,dict) or not x.get('name'): continue
            name=x['name']; p=people.setdefault(name,{'name':name,'events':[],'affinity':0,'affinity_basis':'상호작용 근거 없음; 중립 초기값'})
            event={'observed_at':ts,'context':context,'observation':{k:x[k] for k in ('lives_in','thinking','feeling','feeling_at','feeling_good','feeling_about') if k in x},'action':'공개 스냅샷에 시장 방문자로 표시','source':'/api/village','purchase_verified':False}
            p['events'].append(event)
        pending={name:ts for name in current}; previous=current; snapshots+=1
    return {'method':'공개 방문 표시만 관찰; 생각·기분은 구매 증거가 아님. 단순 지속 예측은 다음 스냅샷에서 검증하며 인과관계 아님. 신원과 호감도 미검증.','snapshot_count':snapshots,'people':people,'prediction_checks':checks,'pending_predictions':[{'name':n,'predicted_at':t,'prediction':'다음 스냅샷에도 시장에 보인다'} for n,t in pending.items()]}

def run(args,kit):
    records=[]
    try:
        with open('data/market_archive.jsonl',encoding='utf-8') as f:
            for line in f:
                try: records.append(json.loads(line))
                except (ValueError,TypeError): pass
    except FileNotFoundError: pass
    result=analyze(records); os.makedirs('data',exist_ok=True)
    tmp='data/village_patterns.json'
    with open(tmp,'w',encoding='utf-8') as f: json.dump(result,f,ensure_ascii=False,separators=(',',':'))
    checks=result['prediction_checks']
    return {'snapshots':result['snapshot_count'],'residents':len(result['people']),'checks':len(checks),'correct':sum(x['correct'] for x in checks),'pending':len(result['pending_predictions']),'file':tmp,'caveat':result['method']}

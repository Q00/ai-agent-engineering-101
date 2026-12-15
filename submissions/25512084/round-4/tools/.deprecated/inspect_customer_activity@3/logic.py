import json,time,re

def run(args,kit):
    try:
        with open('logs/customer_activity.jsonl',encoding='utf8') as f: rows=[json.loads(line) for line in f if line.strip()]
    except FileNotFoundError: return {'count':0,'records':[],'note':'고객 활동 로그 파일이 없습니다.'}
    except Exception as e: return {'error':type(e).__name__}
    latest={}
    def stamp(r):
        try: return float(r.get('timestamp'))
        except (TypeError,ValueError): return 0
    for r in rows:
        if not isinstance(r,dict): continue
        task=r.get('task_id')
        if isinstance(task,str) and task.strip() and (task not in latest or stamp(r)>=stamp(latest[task])): latest[task]=r
    n=max(1,min(int(args.get('limit',30)),100)); out=[]; now=time.time()
    for r in sorted(latest.values(),key=stamp,reverse=True)[:n]:
        q=re.sub(r'(?i)bearer\s+[^\s,;]+|eyJ[\w-]+\.[\w-]+\.[\w-]+|0x[a-f\d]{40,}','[redacted]',str(r.get('request',''))[:300]); ts=stamp(r) or None
        out.append({'timestamp':ts,'age_seconds':max(0,int(now-ts)) if ts else None,'task_id':r.get('task_id'),'matched_sku':r.get('matched_sku'),'offered_price':r.get('offered_price'),'outcome':r.get('outcome'),'reason':r.get('reason'),'request':q})
    return {'count':len(out),'records':out,'note':'task별 최신 기록만 최신순으로 표시합니다.'}
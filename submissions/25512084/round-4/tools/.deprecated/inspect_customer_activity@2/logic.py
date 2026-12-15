import json, time, re

def run(args, kit):
    try:
        with open('logs/customer_activity.jsonl',encoding='utf8') as f:
            rows=[json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return {'count':0,'records':[],'note':'고객 활동 로그 파일이 없습니다.'}
    except Exception as e:
        return {'error':type(e).__name__}
    latest={}
    for r in rows:
        if not isinstance(r,dict): continue
        task=r.get('task_id')
        if isinstance(task,str) and task.strip(): latest[task]=r
    n=max(1,min(int(args.get('limit',30)),100))
    out=[]; now=time.time()
    for r in list(latest.values())[-n:]:
        q=str(r.get('request',''))[:300]
        q=re.sub(r'(?i)bearer\s+[^\s,;]+|eyJ[\w-]+\.[\w-]+\.[\w-]+|0x[a-f\d]{40,}','[redacted]',q)
        try: ts=float(r.get('timestamp')); age=max(0,int(now-ts))
        except (TypeError,ValueError): ts=None; age=None
        out.append({'timestamp':ts,'age_seconds':age,'task_id':r.get('task_id'),'matched_sku':r.get('matched_sku'),'offered_price':r.get('offered_price'),'outcome':r.get('outcome'),'reason':r.get('reason'),'request':q})
    return {'count':len(out),'records':out,'note':'task_id가 없는 기록은 제외했으며 동일 task_id는 최신 기록만 포함했습니다. age_seconds로 요청의 경과 시간을 확인하세요.'}

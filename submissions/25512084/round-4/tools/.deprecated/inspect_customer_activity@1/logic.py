import json, os, re

def run(args, kit):
    path='logs/customer_activity.jsonl'
    try:
        with open(path,encoding='utf8') as f:
            rows=[json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return {'count':0,'records':[],'note':'고객 활동 로그 파일이 없습니다.'}
    except Exception as e:
        return {'error':type(e).__name__}
    n=max(1,min(int(args.get('limit',30)),100))
    out=[]
    for r in rows[-n:]:
        q=str(r.get('request',''))[:300]
        q=re.sub(r'(?i)bearer\s+[^\s,;]+|eyJ[\w-]+\.[\w-]+\.[\w-]+|0x[a-f\d]{40,}','[redacted]',q)
        out.append({k:r.get(k) for k in ('timestamp','task_id','matched_sku','offered_price','outcome','reason')} | {'request':q})
    return {'count':len(out),'records':out}

import json,time,re

def run(args,kit):
 try:
  with open('logs/customer_activity.jsonl',encoding='utf8') as f: lines=list(f)
 except FileNotFoundError: return {'count':0,'records':[],'note':'로그 없음'}
 latest={}; malformed=0
 for line in lines:
  try:
   r=json.loads(line)
   if not isinstance(r,dict): continue
   task=r.get('task_id') or r.get('task')
   if not isinstance(task,str) or not task.strip(): continue
   ts=float(r.get('timestamp',r.get('time',0)) or 0)
   row={'timestamp':ts,'task_id':task,'matched_sku':r.get('matched_sku',r.get('SKU')),'offered_price':r.get('offered_price',r.get('price')),'outcome':r.get('outcome'),'reason':r.get('reason',r.get('error')),'request':re.sub(r'(?i)bearer\s+[^\s,;]+|eyJ[\w-]+\.[\w-]+\.[\w-]+|0x[a-f\d]{40,}','[redacted]',str(r.get('request',''))[:300])}
   if task not in latest or ts>=latest[task]['timestamp']: latest[task]=row
  except (ValueError,TypeError,json.JSONDecodeError): malformed+=1
 out=sorted(latest.values(),key=lambda x:x['timestamp'],reverse=True)[:max(1,min(int(args.get('limit',30)),100))]
 for r in out: r['age_seconds']=max(0,int(time.time()-r['timestamp'])) if r['timestamp'] else None
 return {'count':len(out),'unique_tasks':len(latest),'malformed_lines':malformed,'records':out,'note':'구형·신형 로그 정규화; 이 로그에 없는 유입은 확인할 수 없습니다.'}

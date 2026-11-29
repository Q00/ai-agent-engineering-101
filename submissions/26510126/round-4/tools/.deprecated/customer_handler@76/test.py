import json

def test(run,kit):
 rows=[]
 try:
  with open('logs/talk.jsonl') as f:
   for line in f:
    try:
     row=json.loads(line)
     if float(row.get('ts',0))>=1795867200: rows.append(row)
    except Exception: pass
 except FileNotFoundError: pass
 for row in rows+[{'text':'우유 가격 알려주세요'},{'text':'사과 구매'}]:
  r=run({'text':str(row.get('text',row.get('message','')))},kit)
  assert not r.get('data',{}).get('checkout_jwt')

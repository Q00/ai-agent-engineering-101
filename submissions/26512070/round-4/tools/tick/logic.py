import os,json,time

def run(args,kit):
 path='data/test_conversations_tick.jsonl' if kit.testing else 'data/conversations.jsonl'; state='data/test_order_watch.json' if kit.testing else 'data/order_watch.json'
 try:
  with open(state,encoding='utf-8') as f: s=json.load(f)
 except (FileNotFoundError,ValueError): s={}
 try:
  size=os.path.getsize(path); pos=s.get('offset',0)
  if not isinstance(pos,int) or pos<0 or pos>size: pos=0
  orders=[]
  with open(path,'rb') as f:
   f.seek(pos)
   while True:
    start=f.tell(); line=f.readline()
    if not line: break
    if not line.endswith(b'\n'): f.seek(start); break
    try: row=json.loads(line)
    except (ValueError,UnicodeDecodeError): continue
    if row.get('type')=='order_pending': orders.append({k:row.get(k) for k in ('ts','task_id','context_id','claimed_from_unverified','item','quantity','unit')})
   pos=f.tell()
  os.makedirs('data',exist_ok=True)
  with open(state,'w',encoding='utf-8') as f: json.dump({'offset':pos,'updated':int(time.time())},f)
  return {'wake':bool(orders),'why':'확정 주문 확인 필요' if orders else '', 'orders':orders,'offset':pos}
 except FileNotFoundError:return {'wake':False,'orders':[],'note':'대화 기록 없음'}
 except Exception as e:return {'wake':True,'why':'주문 감시 실패','error':str(e)}

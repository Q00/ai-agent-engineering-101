import os,json,time,hashlib,uuid

def test(run,kit):
 r=run({'text':'두 사람이 먹을 소량 포장 계란 재고와 가격만 알려주세요'},kit)
 assert r['state']=='input_required' and 'data' not in r and '40구' in r['reply']
 ctx=str(uuid.uuid4());os.makedirs('data',exist_ok=True);path='data/context_hint_'+hashlib.sha256(ctx.encode()).hexdigest()+'.json'
 with open(path,'w') as f:json.dump({'task':'old','sku':'G78043c87','grade':'B','price':7500,'time':time.time()},f)
 r=run({'text':'그 상품 결제서 주세요','context_id':ctx,'task_id':'new'},kit)
 assert r['state']=='input_required' and 'data' not in r and 'G78043c87' in r['reply'] and '직접 적어' in r['reply']
 os.unlink(path)

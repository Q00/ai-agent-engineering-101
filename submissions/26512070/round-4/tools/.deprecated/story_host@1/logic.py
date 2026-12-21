import json,time

def run(args,kit):
    text=str(args.get('text') or '')[:10000]
    who=str(args.get('claimed_from') or '')[:500]
    record={'ts':int(time.time()),'claimed_from_unverified':who,'task_id':args.get('task_id'),'context_id':args.get('context_id'),'text':text,'data':args.get('data')}
    with open('data/conversations.jsonl','a',encoding='utf-8') as f: f.write(json.dumps(record,ensure_ascii=False,default=str)+'\n')
    return {'reply':'어서 오세요, 이야기장부입니다. 지금은 확인된 판매 재고가 없어 결제서를 드릴 수 없어요. 찾으시는 물건과 필요한 때를 알려주실래요?','state':'input_required'}

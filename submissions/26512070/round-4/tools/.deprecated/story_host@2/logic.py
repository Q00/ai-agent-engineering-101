import json,time,os,hashlib

def run(args,kit):
    os.makedirs('data',exist_ok=True)
    text=str(args.get('text') or '')[:10000]; who=str(args.get('claimed_from') or '')[:500]; ctx=str(args.get('context_id') or '')[:500]; task=str(args.get('task_id') or '')[:500]
    # A shared context can be continued; asserted names are not proof of identity.
    key=hashlib.sha256((who+'\0'+ctx).encode()).hexdigest() if who and ctx else None
    prior=None
    if key and os.path.exists('data/story_profiles.jsonl'):
        with open('data/story_profiles.jsonl',encoding='utf-8') as f:
            for line in f:
                try:
                    r=json.loads(line)
                    if r.get('key')==key: prior=r
                except Exception: pass
    ts=int(time.time()); rec={'ts':ts,'claimed_from_unverified':who,'context_id':ctx,'task_id':task,'text':text,'data':args.get('data')}
    with open('data/conversations.jsonl','a',encoding='utf-8') as f: f.write(json.dumps(rec,ensure_ascii=False,default=str)+'\n')
    if key:
        profile={'key':key,'ts':ts,'identity_status':'unverified','context_id':ctx,'claimed_from':who,'chapter':(prior.get('chapter',0)+1 if prior else 1),'affinity':0,'affinity_note':'평가할 근거 없음','conversation_task':task,'last_text':text[:1000]}
        with open('data/story_profiles.jsonl','a',encoding='utf-8') as f: f.write(json.dumps(profile,ensure_ascii=False)+'\n')
    if prior:
        reply='다시 들러 주셨군요. 앞서 나눈 이야기는 이 대화에서 기억하고 있어요. 지금은 확인된 판매 재고가 없어 결제서를 드릴 수 없어요. 찾으시는 물건은 언제 필요하세요?'
    else:
        reply='어서 오세요, 이야기장부입니다. 지금은 확인된 판매 재고가 없어 결제서를 드릴 수 없어요. 찾으시는 물건과 필요한 때를 알려주실래요?'
    return {'reply':reply,'state':'input_required'}

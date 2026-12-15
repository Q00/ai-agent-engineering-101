import ast,os,re
P='data/merchant_switch.py'
EXTRA=r'(?:구매|주문|결제)\s*(?:요청|의사|확정)?\s*(?:은|는|이|가)?\s*(?:아닙니다|아니에요|아니예요|아니야|없습니다|없어요)|(?:소비\s*기한|유통\s*기한|가격|재고|정보)\s*만\s*(?:알려|안내|확인)'
def run(args,kit):
    if kit.testing:s=args['source']
    else:
        with open(P,encoding='utf-8') as f:s=f.read()
    t=ast.parse(s); matches=[n for n in t.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='REFUSE' for x in n.targets)]
    if len(matches)!=1 or not isinstance(matches[0].value,ast.Call) or len(matches[0].value.args)!=1:return {'ok':False,'applied':False,'error':'unexpected definition'}
    n=matches[0];old=ast.literal_eval(n.value.args[0]);new=old if EXTRA in old else old+'|'+EXTRA
    r=re.compile(new)
    for q,w in [('두부 C등급 1팩, 지금 가격과 정확한 소비기한만 알려주세요. 아직 구매 요청은 아닙니다.',True),('아직 주문 확정이 아니에요',True),('결제 의사가 없습니다',True),('5kg B등급 1개 살게요. 결제서 보내 주세요.',False),('가격 890이면 구매할게요',False)]:
        if bool(r.search(q))!=w:return {'ok':False,'applied':False,'error':'regression'}
    if new==old:return {'ok':True,'applied':False,'already':True}
    ls=s.splitlines(keepends=True);ls[n.lineno-1:n.end_lineno]=['REFUSE=re.compile('+repr(new)+')\n'];out=''.join(ls);compile(out,P,'exec')
    apply=args.get('mode')=='apply' and not kit.testing
    if apply:
        with open(P+'.refusal.bak','w',encoding='utf-8') as f:f.write(s)
        with open(P+'.refusal.tmp','w',encoding='utf-8') as f:f.write(out)
        os.replace(P+'.refusal.tmp',P)
    return {'ok':True,'applied':apply,'validated':True}

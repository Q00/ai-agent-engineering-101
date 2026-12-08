import os,re
P='data/merchant_switch.py'
PAT=r'(?:^|[,.!?。\s])(?:(?:이번\s*(?:엔|에는)|일단|오늘은|지금은)\s*)?(?:(?:구매|주문|결제)(?:는|를|은)?\s*)?보류\s*(?:할게(?:요|예)?|하겠습니다|할래요)(?=\s*(?:[.!。]|$))'
EX=r'환불|반품|취소|(?:살게|사겠습니다|구매하겠|결제하겠|결제할게)|(?:결제서|체크아웃)[^.!?\n]{0,12}(?:부탁|보내\s*주|발급\s*해\s*주)|(?:이면|라면|경우(?:에)?(?:는)?)[^.!?\n]{0,28}보류'
MARK='    # EXPLICIT_DEFER_V1\n'
ANCH='def answer(args,kit,core):\n'
BLOCK=MARK+f"    raw=str(args.get('text') or '')\n    if re.search({PAT!r},raw) and not re.search({EX!r},raw):\n        return {{'reply':'알겠습니다. 이번 구매는 보류로 이해했고 새 결제서는 발급하지 않았습니다. 감사합니다.','state':'completed'}}\n"
def patch(s):
    if s.count(ANCH)!=1: raise ValueError('unexpected answer definition')
    out=s if MARK in s else s.replace(ANCH,ANCH+BLOCK,1)
    compile(out,P,'exec');return out
def run(args,kit):
    with open(P,encoding='utf-8') as f:s=f.read()
    out=patch(s);changed=out!=s
    apply=changed and args.get('mode')=='apply' and not kit.testing
    if apply:
        with open(P+'.defer.bak','w',encoding='utf-8') as f:f.write(s)
        with open(P+'.defer.tmp','w',encoding='utf-8') as f:f.write(out)
        os.replace(P+'.defer.tmp',P)
    return {'ok':True,'changed':changed,'applied':apply}

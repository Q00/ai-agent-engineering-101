import ast,os,re
from pathlib import Path
P=Path('data/merchant_switch.py')
A='    conditional=bool(COND.search(condition_q))\n'
B='    if not (_explicit_buy(q) and not conditional):\n'
HELP=r'''def _fixed_amount_terms(q, conditional_text):
    pattern=r'(?<![\d,.-])([0-9][0-9,]*)\s*(?:크레딧|원)\s*조건으로(?![가-힣])'
    hits=list(re.finditer(pattern,q))
    if len(hits)!=1 or not _explicit_buy(q):return None,conditional_text
    raw=hits[0].group(1)
    if not re.fullmatch(r'(?:[0-9]{1,9}|[0-9]{1,3}(?:,[0-9]{3}){1,2})',raw):return None,conditional_text
    exposed=pattern.replace('조건으로(?![가-힣])','(조건으로)(?![가-힣])')
    return int(raw.replace(',','')),re.sub(exposed,lambda m:m.group(0)[:-len(m.group(2))],conditional_text)

'''
GUARD="    if fixed_amount is not None and fixed_amount!=p:\n        return {'reply':'요청하신 금액과 현재 가격이 달라 결제서는 발급하지 않았습니다. '+det+' 이 가격으로 구매하실지 확인해 주세요.','state':'input_required'}\n"
def transform(src):
    if 'def _fixed_amount_terms(' in src:return src
    anchor='def _signed_switch('
    if any(src.count(x)!=1 for x in (A,B,anchor)):raise ValueError('unexpected source')
    return src.replace(A,'    fixed_amount,condition_q=_fixed_amount_terms(q,condition_q)\n'+A).replace(B,GUARD+B).replace(anchor,HELP+anchor)

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('bad mode')
    src=P.read_text();out=transform(src);compile(out,str(P),'exec')
    nodes=ast.parse(out);f=next(n for n in nodes.body if isinstance(n,ast.FunctionDef) and n.name=='answer');assert any(isinstance(n,ast.Name) and n.id=='fixed_amount' for n in ast.walk(f))
    changed=out!=src
    if changed and mode=='apply':
        P.with_suffix('.amount_confirm.bak').write_text(src);tmp=P.with_suffix('.amount_confirm.tmp');tmp.write_text(out);os.replace(tmp,P)
    return {'ok':True,'changed':changed,'applied':changed and mode=='apply'}

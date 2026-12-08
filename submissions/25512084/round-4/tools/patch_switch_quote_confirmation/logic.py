import os,re
from pathlib import Path
P=Path('data/merchant_switch.py')
A='    conditional=bool(COND.search(condition_q))\n'
B='    if not (_explicit_buy(q) and not conditional):\n'
H='def _signed_switch('
HELP=r'''_ECHO_HEAD=re.compile(r'^(?:그\s*조건이면\s*구매하겠습니다[.!]\s*독도사랑\s*새청무\s*쌀\s*5\s*kg\s*,|(?:네[,]?\s*)?구매\s*의사\s*있습니다[.!]\s*방금\s*안내하신)\s*([0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*크레딧\s*,\s*([ABC])\s*등급\s*,\s*잔여\s*([0-9]{1,5})\s*시간(?:인\s*해당\s*상품에\s*한정해서|\s*조건의\s*해당\s*쌀에\s*대한)\s*서명\s*결제서를\s*(?:지금\s*)?발급해\s*주세요[.!]?$',re.I)
def _quote_echo(q):
    hit=_ECHO_HEAD.fullmatch(q.strip())
    if hit:return int(hit[1].replace(',','')),hit[2].upper(),int(hit[3])

def _quote_echo_ok(terms,mem,sku,grade,price,unit,exp,left):
    return bool(mem and sku=='g08f8a849' and terms[0]==price==mem.get('price') and terms[1]==grade==mem.get('grade') and sku==mem.get('sku') and unit and unit==mem.get('unit') and exp and exp==mem.get('expires_at') and int(left//3600)==terms[2])

'''
GUARD="    if echo and not _quote_echo_ok(echo,previous,s,ug,p,u.get('unit'),exp,left):\n        return {'reply':'앞서 안내한 조건을 그대로 확인하지 못해 결제서를 발급하지 않았습니다. '+det+' 이 조건으로 구매하실지 말씀해 주세요.','state':'input_required'}\n"
def transform(src):
    if 'def _quote_echo(' in src:return src
    if 'def _fixed_amount_terms(' not in src or any(src.count(x)!=1 for x in (A,B,H)):raise ValueError('unexpected source')
    return src.replace(A,"    echo=_quote_echo(raw) if args.get('context_id') or args.get('task_id') else None\n    conditional=bool(not echo and COND.search(condition_q))\n").replace(B,GUARD+B).replace(H,HELP+H)
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('bad mode')
    src=P.read_text();out=transform(src);compile(out,str(P),'exec');changed=src!=out
    if changed and mode=='apply':
        P.with_suffix('.quote_echo.bak').write_text(src);tmp=P.with_suffix('.quote_echo.tmp');tmp.write_text(out);os.replace(tmp,P)
    return {'ok':True,'changed':changed,'applied':changed and mode=='apply'}
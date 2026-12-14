import fcntl,hashlib,re,runpy,time
from pathlib import Path

DIGEST='7b8d69844e745daeeedea0eb7ea41632b3af4baf3c6ab70671e22595aa0df3b7'
QUESTION='다음 장에는 무엇이 필요하세요? 들여놓겠습니다.'
OTHER=re.compile(r'지금|현재|재고|수량|기한|가격|결제|체크아웃|checkout|구매할\s*수|살\s*수|송금|환불|서명|고장|다시 보내|사겠습니다|구매할게|얼마|예산',re.I)

def previous():
    p=Path('tools/.deprecated/shop_home_visit@2/logic.py')
    if hashlib.sha256(p.read_bytes()).hexdigest()!=DIGEST:raise ValueError('unapproved interview predecessor')
    return runpy.run_path(str(p))

def decorate(args,kit,get,root,reply,out,first,phase2):
    base=previous()
    return base['decorate'](args,kit,get,root,reply,{**out,'data':{}},first,phase2)

def last_sale(*a):return previous()['last_sale'](*a)
def shopper_file(*a):return previous()['shopper_file'](*a)
def read(*a):return previous()['read'](*a)
def observe(*a):return previous()['observe'](*a)

def receive(args,parsed):
    turns=args.get('history') or []
    last=turns[-1] if turns and isinstance(turns[-1],dict) else {}
    text=str(args.get('text') or '')
    data=args.get('data')
    if isinstance(data,dict) and data.get('sku'):return False
    return bool(QUESTION in str(last.get('you') or '') and not OTHER.search(text) and
                (parsed.get('items') or parsed.get('skus')))

def interview(root,args,result,parsed,now):
    return result

def run(args,kit):
    return {'description':'A2A history adapter; no purchase promises'}

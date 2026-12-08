from pathlib import Path
import ast, os
TAG='# RELEVANT_STOCK_FALLBACK_V1'
OLD="""        brief=core.stock_brief(inv,cn,now)
        if brief:
            msg='말씀하신 조건에 바로 맞는 재고는 지금 없지만, 판매 가능한 재고는 '+', '.join(brief)+' 입니다. 원하시는 상품·등급·예산을 알려주시면 그 기준으로 다시 확인해 드리겠습니다.'
        else:
            msg='지금은 판매 가능한 실재 재고가 없습니다. 다음 입고가 확인되면 다시 안내드리겠습니다.'
"""
NEW="""        # RELEVANT_STOCK_FALLBACK_V1
        if re.search(r'전체\\s*(?:재고|상품|품목)|(?:재고|상품|품목)\\s*(?:전체|목록|리스트)|(?:판매|구매)\\s*가능한\\s*(?:상품|품목)\\s*(?:목록|전부|모두)',q):
            brief=core.stock_brief(inv,cn,now)
            msg=('현재 판매 가능한 재고 일부입니다: '+', '.join(brief)+'.') if brief else '지금은 판매 가능한 실재 재고가 없습니다.'
        else:
            msg='말씀하신 조건을 충족하는 판매 가능 재고는 현재 확인되지 않습니다.'
"""
def patch(src):
    if TAG in src: return src
    if src.count(OLD)!=1: raise ValueError('fallback block changed')
    out=src.replace(OLD,NEW,1)
    compile(out,'merchant_switch.py','exec')
    t=ast.parse(out); a=next(f for f in t.body if isinstance(f,ast.FunctionDef) and f.name=='answer'); assert a
    return out

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'): return {'ok':False,'error':'mode'}
    p=Path('data/merchant_switch.py')
    try:
        src=p.read_text(); out=patch(src)
        if mode=='apply' and src!=out:
            Path('data/merchant_switch_stock_fallback.bak').write_text(src)
            with p.open('r+',encoding='utf-8') as f:
                if f.read()!=src: return {'ok':False,'error':'concurrent edit'}
                f.seek(0); f.write(out); f.truncate(); f.flush(); os.fsync(f.fileno())
        return {'ok':True,'mode':mode,'changed':src!=out}
    except (OSError,ValueError,SyntaxError,AssertionError,StopIteration) as e: return {'ok':False,'error':str(e)}
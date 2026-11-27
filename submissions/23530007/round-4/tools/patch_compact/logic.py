import os
SRC = 'state/shop_a2a_v30.py'
SAMPLE = ('주문서 3개입니다.\n'
  '1번 2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급 (SKU G3c4127d8) A등급, 기한 27일 남음, 6,170원(정가 7,700원)\n'
  '2번 한계란 난각번호 1번 계란 무항생제 유정란 20구 (SKU Gab7c8b3d) B등급, 기한 2일 남음, 7,010원(정가 12,900원)\n'
  '3번 한상궁김치 총각김치 2kg/단단한 알타리 무김치 (SKU G02f9f99c) B등급, 기한 3일 남음, 8,440원(정가 14,500원)\n'
  '"다음"이라고 하시면 다음 주문서를 드려요.')

def check(src):
    ns = {'__name__': 'pc'}
    exec(compile(src, SRC, 'exec'), ns)
    r = ns['compact']({'reply': SAMPLE, 'data': {'checkout_jwt': 'x', 'sku': 'G3c4127d8', 'name': '쌀', 'grade': 'A', 'price': 6170}})
    out = r['reply']
    ok = ('1)' in out and '2)' in out and '3)' in out and len(out) <= 200)
    return ok, out

def run(args, kit):
    src = open(SRC, encoding='utf-8').read()
    already = 'rows[:2]' not in src and 'cs[:2]' not in src
    new = src.replace('enumerate(rows[:2])', 'enumerate(rows[:4])').replace('enumerate(cs[:2])', 'enumerate(cs[:4])')
    ok0, out0 = check(src)
    ok, out = check(new)
    res = {'already': already, 'old_ok': ok0, 'new_ok': ok, 'new_out': out, 'old_out': out0, 'written': False}
    if args.get('apply') and ok and not already and not kit.testing:
        bak = 'state/shop_a2a_v30_bak2.py'
        with open(bak + '.tmp', 'w', encoding='utf-8') as f:
            f.write(src)
        os.replace(bak + '.tmp', bak)
        with open(SRC + '.tmp', 'w', encoding='utf-8') as f:
            f.write(new)
        os.replace(SRC + '.tmp', SRC)
        res['written'] = True
    return res

"""egg_catalog_reply v16 test: the whole v15 suite on the v15 run (regression), then the v16 stock answers.
In-memory inventory, card and journal; no network, no file writes, never a checkout. Each case is pass or its cause."""
import traceback
from runpy import run_path

NOW = 1_796_740_000
JANG = '미소진 옥수수 PLA 생분해 망사 수세미 10P, 이 상품 한 가지의 오늘 실재고와 등급·가격을 확인해 주세요.'
YOO = ('안녕하세요. 세탁용품이랑 바쁜 날 먹을 1인분 즉석조리식품 재고 있나요? 실제 판매 가능한 상품의 정확한 이름·규격·등급·'
       '소비기한·가격 알려주세요. 조건 맞는 게 있으면 결제서 부탁드려요.')
JEON = ('안녕하세요. 반려견 있는 집에서 쓸 실내용 탈취제나 털 청소용품 찾고 있어요. 오늘 실제 재고가 있으면 상품명, 등급, 가격 '
        '알려주세요.')
LIM = '안녕하세요. 집수리용 AA·AAA 건전지나 충전지 재고가 오늘 실제로 있나요?'
MO_BUY = ('네, 더알찬곡물 국산 현미 2kg 1봉 B등급, 6,900원, 소비기한 2026-12-23 21:48 조건으로 지금 구매 확정합니다. '
          '이 조건 그대로 서명된 결제서를 발급해 주세요.')
MO_SIG = '보내주신 결제서를 사용했는데 가게 지갑 서명이 맞지 않아 결제가 거부됐습니다. 정상 서명 결제서를 다시 보내주실 수 있나요?'


def U(unit, sku, name, grade, exp=None, cat=''):
    return {'unit': unit, 'sku': sku, 'name': name, 'grade': grade, 'expires_at': exp, 'category': cat, 'cost': 1000}


ROWS = [U('u-scr', 'G6ccdd589', '미소진 옥수수 PLA 생분해 망사 수세미 10P', 'A', cat='주방용품>주방용품>주방수납정리/음식보관용품'),
        U('u-frb', 'G0176d541', '천일식품 햄야채볶음밥 250g x 10봉', 'B', NOW + 86400 * 10, '식품>기타 가공식품>기타 가공식품'),
        U('u-frr', 'G0176d541', '천일식품 햄야채볶음밥 250g x 10봉', 'C', NOW + 86400 * 6, '식품>기타 가공식품>기타 가공식품'),
        U('u-deo', 'G1e36ccae', '코코도르 섬유 향기 탈취제 500ml X 2개 (룸스프레이 섬유향수)', 'B', cat='청소/생활잡화>청소/세탁/정리용품>청정제/탈취제'),
        U('u-egg', 'Gab7c8b3d', '한계란 난각번호 1번 계란 무항생제 유정란 20구', 'C', NOW + 86400, '식품>계란/유제품>계란'),
        U('u-tof', 'Gd0204ca5', '[농협] 안동생명콩 국산콩 연두부 300g×5팩', 'B', NOW + 1800, '식품>김치/반찬/즉석요리>반찬/젓갈'),
        U('u-brn', 'G2b27288a', '더알찬곡물 국산 현미 2kg 1봉 26년산 잡곡', 'B', NOW + 86400 * 15, '식품>시리얼/곡물/콩류>곡물'),
        U('u-mel', 'G31c40343', 'BADAM 볶음용 지리멸치 150g x 2봉', 'B', NOW + 86400 * 9, '식품>해산물>가공/조리 생선')]


def P(unit, sku, grade, price, q=1):
    return {'unit': unit, 'sku': sku, 'grade': grade, 'price': price, 'quantity': q, 'name': unit}


CARD = {'products': [P('u-scr', 'G6ccdd589', 'A', 11900), P('u-frb', 'G0176d541', 'B', 10500), P('u-frr', 'G0176d541', 'C', 9800, 0),
                     P('u-deo', 'G1e36ccae', 'B', 8900), P('u-egg', 'Gab7c8b3d', 'B', 8550),          # card grade stale (B vs C)
                     P('u-tof', 'Gd0204ca5', 'B', 6590), P('u-brn', 'G2b27288a', 'B', 6900, 0), P('u-mel', 'G31c40343', 'B', 5740, 0)]}
STATE = {'units': {'u-frr': {'phase': 'legacy', 'buyer': None}, 'u-brn': {'phase': 'delivery_unknown', 'buyer': '모경수-0595'},
                   'u-mel': {'phase': 'sent', 'buyer': '김영아-d748'}}}
OTHERS = {'u-frr'}


def test(run, kit):
    g = run.__globals__
    v15 = g['_v15']
    results = {}

    def case(name):
        def deco(fn):
            try:
                fn()
                results[name] = 'pass'
            except Exception as exc:
                results[name] = f'FAIL: {type(exc).__name__}: {exc}'[:300] + ' @ ' + traceback.format_exc().splitlines()[-3].strip()[:120]
            return fn
        return deco

    @case('regression: egg_catalog_reply v15 suite on the v15 run (-> v13, v12, v11, checkout v10 -> v6)')
    def _():
        out = run_path('a2a-catalog-runtime/v15-request-is-purchase/test.py')['test'](v15['run'], kit)
        assert out['passed'] == out['cases'], out

    ans = lambda text: g['answer'](text, ROWS, CARD, STATE, OTHERS, NOW)

    @case('1 장광숙 14:18: exact 수세미 product -> listed with grade and price (was the clarify text)')
    def _():
        out = ans(JANG)
        assert out and '수세미 10P · A등급 · 11,900크레딧' in out and '정확히 확인할' not in out, out
        assert '결제서 보내 주세요' in out and '탈취제' not in out, out

    @case('2 유태희 17:39: 1인분 즉석조리식품 -> sellable 햄야채볶음밥 B only (reserved C unit never listed)')
    def _():
        out = ans(YOO)
        assert out and '햄야채볶음밥 250g x 10봉 · B등급 · 10,500크레딧' in out and '9,800' not in out, out

    @case('3 전웅수 00:18: 실내용 탈취제 -> 코코도르 섬유 탈취제 listed')
    def _():
        out = ans(JEON)
        assert out and '코코도르 섬유 향기 탈취제' in out and '8,900크레딧' in out, out

    @case('4 no related stock (건전지, 섬유유연제, 찹쌀땅콩) -> None, never a no-stock claim from v16')
    def _():
        assert ans(LIM) is None
        assert ans('세탁세제나 섬유유연제 재고 있나요?') is None, ans('세탁세제나 섬유유연제 재고 있나요?')
        assert ans('안주로 볶음땅콩이나 찹쌀땅콩 재고 있나요?') is None

    @case('5 card grade differs from the certified grade -> that unit skipped, the rest still answered')
    def _():
        assert g['sellable'](ROWS, CARD, STATE, OTHERS, NOW)
        assert ans('유정란 20구 재고 있나요?') is None
        assert '수세미' in ans('유정란이랑 수세미 재고 있나요?')

    @case('6 invoice cutoff (expiry - 1 h) passed -> not listed; reserved/offered units never listed')
    def _():
        assert ans('연두부 재고 있나요?') is None
        assert ans('현미 재고 있나요?') is None and ans('멸치 재고 있나요?') is None
        units = {r['unit'] for r, p in g['sellable'](ROWS, CARD, STATE, OTHERS, NOW)}
        assert units == {'u-scr', 'u-frb', 'u-deo'}, units

    @case('7 inquiry filter: purchase confirmation, checkout request, resend/signature complaint, cancel, data, reservation holder -> not v16')
    def _():
        inq = lambda text, **kw: g['inquiry'](dict({'text': text, 'claimed_from': 'x-1'}, **kw), STATE)
        assert inq(JANG) and inq(YOO) and inq(JEON)
        assert not inq(MO_BUY) and not inq(MO_SIG)
        assert not inq('햄야채볶음밥 B등급 10,500원 결제서 보내 주세요')
        assert not inq('볶음밥 재고 있나요? 아까 주문은 취소할게요') and not inq('수세미 재고 있나요?', data={'x': 1})
        assert not inq('수세미 재고 있나요?', history=[{'them': '결제가 거부됐어요'}])
        assert not g['inquiry']({'text': '수세미 재고 있나요?', 'claimed_from': '모경수-0595'}, STATE)

    @case('8 run(): v15 clarify/defer + plain inquiry -> v16 listing; no match -> defer; signed or other answers untouched')
    def _():
        saved_run, saved_load = v15['run'], g['load']
        try:
            g['load'] = lambda k: (ROWS, CARD, STATE, OTHERS)
            g['time'] = type('T', (), {'time': staticmethod(lambda: NOW), 'monotonic': staticmethod(lambda: 0.0)})
            for v15_out in ({'reply': '정확히 확인할 상품명 또는 규격을 알려주세요. 여러 품목이면 각각 적어 주세요.', 'state': 'input_required'},
                            {'defer': True}):
                v15['run'] = lambda a, k, o=v15_out: dict(o)
                out = run({'text': JANG, 'claimed_from': 'x-1'}, kit)
                assert out.get('state') == 'input_required' and '수세미' in out['reply'] and 'data' not in out, out
                assert run({'text': LIM, 'claimed_from': 'x-1'}, kit) == {'defer': True}
            signed = {'reply': '결제서는 data.checkout_jwt', 'data': {'checkout_jwt': 'a.b.c'}, 'state': 'completed'}
            v15['run'] = lambda a, k: dict(signed)
            assert run({'text': JANG, 'claimed_from': 'x-1'}, kit) == signed
            other = {'reply': '세탁세제: 현재 확인된 실재고가 없습니다.', 'state': 'input_required'}
            v15['run'] = lambda a, k: dict(other)
            assert run({'text': JANG, 'claimed_from': 'x-1'}, kit) == other
            v15['run'] = lambda a, k: {'defer': True}
            assert run({'text': MO_BUY, 'claimed_from': 'x-1'}, kit) == {'defer': True}
            assert run({'mode': 'preflight', 'text': JANG}, kit) == {'defer': True}
            def boom(k): raise OSError('inventory down')
            g['load'] = boom
            assert run({'text': JANG, 'claimed_from': 'x-1'}, kit) == {'defer': True}
        finally:
            v15['run'], g['load'] = saved_run, saved_load
            import time as _t
            g['time'] = _t

    failed = {k: v for k, v in results.items() if v != 'pass'}
    assert not failed, failed
    return {'cases': len(results), 'passed': len(results), 'results': results}

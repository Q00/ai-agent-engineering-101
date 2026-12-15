from runpy import run_path
from unittest.mock import patch


def test(run, kit):
    actual = run.__globals__.get('invoke', run)
    env = actual.__globals__
    run_path('a2a-catalog-runtime/v9-purchase-qualification/test.py')['test'](actual, kit)
    egg = '한계란 난각번호 1번 계란 무항생제 유정란 20구 C등급 6,290원, 한 개 바로 살게요. 이 상품에 맞는 서명된 결제서 주세요.'
    kimchi = '그 총각김치 2kg B등급 7,990원, 안내해 주신 기한 조건으로 한 개 살게요. 결제서 보내주세요.'
    rice = '햅쌀 씻어나온쌀 5kg 상등급 1개 살게요. 말씀하신 11,490크레딧으로 지금 재고 다시 확인하고 해당 상품의 서명된 결제서를 발급해 주세요.'
    meal = '아까 말씀드린 볶음밥 1세트 살게요. 지금 재고랑 B등급, 소비기한, 14,750원 조건 그대로인지 확인해서 서명된 결제서 부탁합니다.'
    for text, sku in ((egg, 'Gab7c8b3d'), (kimchi, 'G02f9f99c'), (rice, 'G0467ce40'), (meal, 'G029cc05b')):
        parsed = env['purchase_request']({'text': text})
        assert parsed and parsed['sku'] == sku and not parsed['ready'], text
    with patch.dict(env['catalog'], read=lambda _: {'units': {'fixture': {
            'sku': 'G029cc05b', 'phase': 'delivery_unknown', 'price': 14750}}}):
        assert '기존 예약' in run({'text': meal}, kit)['reply']
    return 'v9 regression and four real buyer request replays'

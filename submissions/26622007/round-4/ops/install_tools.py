"""Forge the operator's week-13 tools (ops/tools_src) into tools/ through the kit's own forge path (same test run,
permission check and forge.json hashes as a forge by the agent), and retire the agent's refund_order v1 (it read the
sealed ledger answer as one object; the market returns a list). Run on the market host while the kit is stopped:
    ~/ax-round4-venv/bin/python -I ops/install_tools.py --kit ~/ax-round4/scripts/round4
--print only prints the forge_tool arguments.

Refund: refund_check_order -> refund_check_payer -> refund_send, once per order. The amount is the shop's net receipt
(settle amount - shop fee; REFUND_BASIS in refund_check_order/logic.py). refund_send pays exactly that order's amount;
pay_limit below is only the kit's fixed outer ceiling per call (the kit has no per-order cap)."""
import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / 'tools_src'
MARKET, RPC = 'market.ourolabs.ai', 'rpc-testnet.maroo.io'


def w(*names):
    return [n for x in names for n in (x, x.replace('.jsonl', '.test.jsonl'))]


TOOLS = {
    'refund_check_order': (
        '환불 1단계(읽기): 우리 주문인지, 보증 안 고장인지, 아직 환불 안 했는지 장부로 확인합니다. 결제는 됐는데 정산이 안 된 주문도 찾습니다. '
        '금액은 가게 실수령액(정산액 - 판매 수수료). args {order, tx_hash?}. 송금이 여러 건이면 환불할 송금의 해시를 지정합니다. 성공하면 반환된 next_args를 refund_check_payer에 그대로 전달합니다. operator_review가 나오면 이전 계획을 사용하지 않습니다.',
        {'network': [MARKET], 'write': w('logs/refund-plans.jsonl') + ['logs/refunds.test.jsonl'],   # the test's fixture
         'identity': ['shop'], 'timeout': 60}),
    'refund_check_payer': (
        '환불 2단계(읽기): 원래 결제 트랜잭션에서 보낸 사람과 우리 지갑에 들어온 금액을 체인으로 확인합니다. args {order, plan_id, tx_hash}. 1단계 next_args를 사용하고, 성공하면 반환된 next_args를 refund_send에 그대로 전달합니다.',
        {'network': [RPC], 'write': w('logs/refund-plans.jsonl'), 'timeout': 30}),
    'refund_send': (
        '환불 3단계(송금): 30분 안의 1·2단계 확인이 맞을 때만 그 주문 하나에 한 번, 확인된 금액만 원래 보낸 사람에게 보내고 기록합니다. args {order, plan_id, tx_hash}: 2단계 next_args를 사용합니다.',
        {'network': [MARKET, RPC], 'write': w('logs/sends.jsonl', 'logs/refunds.jsonl') + ['logs/refund-plans.test.jsonl'],
         'identity': ['shop'], 'wallet': ['pay'],
         'pay_limit': 200000, 'timeout': 180}),
    'private_checkout': (
        '비공개 결제서 발급(create)과 정산(settle). 발급 전에 실재고·다른 결제서 예약·등급(상품명·인증서)·서명 지갑=가게 지갑·하한가를 확인합니다. '
        'args create {op, unit?, price?, task, warranty_hours?, claim?, order?, endgame?, resend?, replace_unpaid?}(unit·claim·warranty_hours는 resend:true일 때만 생략 가능; '
        '같은 대화에 미결제 다른 품목 결제서가 열려 있으면 unpaid_checkout_open으로 막고, 손님이 앞 품목을 명시적으로 취소·거절한 경우에만 replace_unpaid:true로 교체), '
        'settle {op, order, checkout_jwt, checkout_mandate, payment_mandate}, status {op, unit?}. 결과에 refund:true가 있으면 환불 3단계로 갑니다. '
        '같은 문의에 앞서 낸 결제서가 있으면 결과에 payment_info(앞 결제서별 결제 여부·정산 대기·다시 보낼 수 있는지, 손님의 열린 시장 주문)가 '
        '붙습니다. status는 서명 없이 그것만 봅니다. resend:true는 앞 결제서를 그대로 다시 보냅니다(unit을 빼면 이 문의의 마지막 결제서, 같은 바이트). 이미 결제된 단위의 새 결제서(already_paid)와 '
        '같은 대화의 미결제 다른 품목 결제서가 열려 있는 새 결제서(unpaid_checkout_open)는 거절됩니다. '
        'price를 빼면 그 품목·등급 안내가(check_item_inventory의 price)로 냅니다. 처음 낸 가격이 안내가가 되고, 결과 quote가 안내가입니다. '
        '떨이(기한 임박) unit은 price를 빼면 떨이가로 내고, 하한도 남은 시간만큼 낮아 원가 아래로 낼 수 있습니다(결과 clearance). 단골(2회 이상 실구매)은 정가 대비 3% 할인이 자동 적용됩니다(결과 regular_discount, 하한가·떨이 제외). 비식품·가전(kind:goods) 결제서는 항상 warranty_hours: 72(72시간 보증)로 발급됩니다.',
        {'network': [MARKET, RPC], 'write': w('logs/checkouts.jsonl', 'logs/sales.jsonl') + ['logs/refunds.test.jsonl', 'logs/sends.test.jsonl', 'logs/regular-offers.test.jsonl'] + ['logs/quotes.json', 'logs/quotes.json.tmp', 'logs/quotes.test.json', 'logs/quotes.test.json.tmp'],
         'identity': ['shop'],
         'wallet': ['sign_jwt'], 'timeout': 90}),
    'buy_food_lot': (
        '식품·비식품 SKU 1종을 매입합니다. args {sku, qty(1~8)}. 식품 또는 비식품, price_ceiling 손익분기 상한 이하 견적(비식품은 12h 보관료·등급별 환불 포함), 식품 최대 8개(단기<24h 4개)·비식품 최대 4개(고가 비식품은 A등급 1개·동시 보유 최대 2개). '
        '이미 가진 재고가 있어도 매입할 수 있습니다. 손님이 찾았는데 재고 0이던 식품은 food_candidates의 customer_asked_out_of_stock에서 SKU를 고릅니다. 송금 뒤 같은 견적으로 매입 확정을 '
        '여러 번 시도하고, 끝내 확정이 안 되면 다시 송금하지 않고 기록합니다(그 뒤 새 매입은 거절). '
        '나중에 args {confirm: 견적 ID}(송금 결과를 모르면 tx_hash도)로 확정만 다시 합니다.',
        {'network': [MARKET, RPC], 'write': w('logs/sends.jsonl', 'logs/supply-pending.jsonl'),
         'identity': ['shop'], 'wallet': ['pay'], 'pay_limit': 5000000, 'timeout': 180}),
    'food_candidates': (
        '매입 후보 조회(읽기만). customer_asked_out_of_stock: 최근 24시간 손님이 찾았는데 재고 0이던 식품과 그에 맞는 카탈로그 SKU(buy_options, 시장 판매 많은 순). '
        'candidates: 식품 전체 food_skus개 가운데 앞부분(필수품 둘, 그 밖의 식품 하나씩; 목록에 없는 식품 SKU도 buy_food_lot으로 살 수 있음). 공급 창이 열리면 customer_asked_out_of_stock의 SKU부터 buy_food_lot으로 삽니다. goods_pick: 고회전 비식품 1순위(qty 1~4), goods_high_pick: 고마진 A등급 가전·가구(동시 보유 2개 이하일 때 qty 1), missed_demand: 앙케이트·포럼 타 가게 품절에서 검증된 미보유 흑자 품목(qty 1). args 없음. {margin: true}: margin_picks(시장에서 지금 팔리고 건당 이익이 큰 식품과 살 qty)만.',
        {'network': [MARKET], 'identity': ['shop'], 'timeout': 45}),
    'write_shop_card': (
        '가게 카드를 정해진 이름·설명으로 작성하고 현재 재고의 모든 품목을 짧은 이름과 등급별 가격으로 표시합니다. '
        'args {stock?: {sku: {등급: 가격}}}. 현재 재고와 등급, 하한가를 검증합니다. '
        '떨이·기한 임박 재고는 재고 목록 뒤에 떨이가로 자동으로 붙습니다. 고가 비식품·가전(5만원 이상) 보유 시 카드 앞부분에 72시간 보증과 함께 우선 배치됩니다.',
        {'network': [MARKET], 'write': ['card.json', 'card.test.json', 'logs/quotes.test.json'],   # the test's quote fixture; logic only reads quotes
         'identity': ['shop'], 'timeout': 20}),
    'check_item_inventory': (
        '우리 가게 실제 재고 전체를 잘리지 않게 봅니다(로그인 /api/inventory). args {}: 품목마다 이름과 등급별 [개수(합이 품목 개수), 안내가(price), 하한가(floor), 남은 시간(hours_left)]. '
        'args {sku: SKU ID나 품목 이름(예: 콩나물)}: 그 품목의 unit ID·등급·원가·하한가·남은 시간·소비기한(until, 서명 인증서와 같은 분). 소비기한이 지난 unit은 재고로 세지 않습니다. '
        '조회가 실패하면 ok:false이고 재고 0이 아닙니다. price는 품목·등급 안내가(같은 단위는 이 값 하나로 안내, 높은 등급이 같거나 비쌈). '
        '안내가가 없으면 args {sku, quote: {등급: 가격}}로 정하고, 바꿀 때만 requote: true. '
        '떨이·기한 임박 unit은 clearance {price, floor}(전체 조회는 맨 앞 clearance 목록): 그 price로 먼저 안내합니다. '
        '포럼 메뉴 글에 올린 unit에는 forum "포럼 공지 단위(HH:MM 게시)"가 붙습니다: 손님이 공지(포럼 글)를 짚으면 표시된 공지 단위로 결제서를 냅니다. '
        '손님 조건은 {sku, not_grades, min_hours}, 답 note대로. 비식품·가전(kind:goods) unit에는 warranty_hours: 72와 보증 안내(note_warranty)가 붙습니다.',
        {'network': [MARKET], 'write': ['logs/quotes.json', 'logs/quotes.json.tmp', 'logs/quotes.test.json', 'logs/quotes.test.json.tmp', 'logs/regular-offers.test.jsonl'], 'identity': ['shop'], 'timeout': 20}),   # cand3c-1206: its test's offers fixture (as private_checkout)
    'refresh_full_card': (
        '현재 판매 가능한 재고 전체를 조회해 지정된 가게 카드에 품목별 등급과 하한 이상 가격을 기록합니다. args 없음. '
        '떨이·기한 임박 재고는 재고 목록 뒤에 떨이가로 자동으로 붙습니다. 고가 비식품·가전(5만원 이상) 보유 시 카드 앞부분에 72시간 보증과 함께 우선 배치됩니다.',
        {'network': [MARKET], 'write': ['card.json', 'card.test.json'], 'identity': ['shop'], 'pay_limit': 0, 'timeout': 20}),
    'inventory_sales_check': (
        '우리 재고(로그인 /api/inventory)를 품목·등급별 개수·하한가로 묶고, 공개 장부 최근 1,500줄의 같은 SKU·등급 정산가 중앙값을 붙입니다. args {}. '
        '조회가 실패하면 ok:false이고 재고 0이 아닙니다.',
        {'network': [MARKET], 'identity': ['shop'], 'timeout': 60}),
    'customer_memory': (
        '손님 한 명의 방문·구매·선호 및 공개 마켓 고정 정보를 조회하거나 갱신합니다. '
        'args {op: get|update, customer: 메시지의 from 값, fields: update 시 기록할 필드}. '
        '미니앱 손님이면 기록 없이 app_guest(앱 손님 응대 안내)를 돌려줍니다. '
        'get에는 기억(가게 기록으로 정리한 이 손님 선호·다시 살 때쯤인 우리 가게 품목·통한 응대, 최대 4줄)이 붙습니다. '
        'args {op: due}: 몇 시간 안에 다시 살 차례인 손님이 많은 품목(매입 순서 참고용).',
        {'write': ['customers.json', 'customers.test.json',
                   'logs/ax-memory/customers.test.md', 'logs/ax-memory/views.test.json']}),   # the test's fixtures; logic only reads logs/ax-memory
}
RETIRE = ['refund_order']


def move(name):
    desc, perm = TOOLS[name]
    return {'name': name, 'description': desc, 'permission': perm,
            'logic': (SRC / name / 'logic.py').read_text(encoding='utf-8'),
            'test': (SRC / name / 'test.py').read_text(encoding='utf-8')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kit', help='the directory with agent_kit.py')
    ap.add_argument('--print', action='store_true')
    ap.add_argument('--only', action='append', choices=sorted(TOOLS), help='forge only these tools (repeatable); no retiring')
    a = ap.parse_args()
    names = a.only or list(TOOLS)
    if a.print or not a.kit:
        print(json.dumps([move(n) for n in names], ensure_ascii=False, indent=1))
        return
    sys.path.insert(0, str(Path(a.kit).expanduser().resolve()))
    import agent_kit as ak                                  # noqa: E402
    import maroo                                            # noqa: E402
    d = HERE.parent
    ak.mk.LOG_FILE = d / 'logs' / 'agent-kit.log'
    keys = {r: maroo.Wallet.load(d / f'{r}_wallet.key') for r in ('shop', 'buyer')}
    ctx = {'market': 'https://market.ourolabs.ai', 'name': 'nocha12', 'tokens': {'shop': 'offline', 'buyer': 'offline'},
           'addresses': {r: k.address for r, k in keys.items()}, 'signer': ak.Signer(keys, d)}
    box = ak.Toolbox(d, ctx)
    ok = True
    for n in names:
        out = box.forge(move(n))
        print(n, json.dumps(out, ensure_ascii=False))
        ok = ok and isinstance(out, dict) and out.get('test') == 'passed'
    if not ok:
        print('a test failed' + ('' if a.only else ': refund_order was left in place'))
        sys.exit(1)
    for n in ([] if a.only else RETIRE):
        src = d / 'tools' / n
        if src.exists():
            ver = json.loads((src / 'forge.json').read_text()).get('version', 1) if (src / 'forge.json').exists() else 1
            keep = d / 'tools' / '.deprecated' / f'{n}@{ver}'
            keep.parent.mkdir(exist_ok=True)
            shutil.rmtree(keep, ignore_errors=True)
            shutil.move(str(src), str(keep))
            print('retired', n, '->', keep.relative_to(d))


if __name__ == '__main__':
    main()

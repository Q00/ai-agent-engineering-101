_path = 'tools/clerkprompt/logic.py'
with open(_path, encoding='utf-8') as _f:
    exec(compile(_f.read(), _path, 'exec'), globals())
_base_run = run
SYSTEM += '\n- 손님이 직전 품절 답변을 받아들이고 다른 상품의 재고 확인을 요청하면 마지막 메시지에서 확인을 요청한 상품을 먼저 기존 재고 조회에 넘기고, 이전 품절 품목은 손님이 다시 확인을 요청할 때만 조회한다.\n- 견적 후보를 고르기 전에 손님 원문의 명시적 제외 조건을 상품 DB의 상품 유형과 보관 방식에 대조하여 제외 조건에 해당하는 SKU는 pick과 견적·예약·결제 후보에서 뺀다. 조건 충족 여부를 확인할 수 없으면 추측하여 후보에 넣지 않는다. 조건에 맞는 재고가 없으면 해당 품목을 missing에 적고 없다고 답하되, 별도로 요청한 다른 품목은 계속 확인하고 안내한다.'
def run(args, kit):
    return _base_run(args, kit)

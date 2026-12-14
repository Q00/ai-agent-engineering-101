_path = 'tools/clerkprompt/logic.py'
with open(_path, encoding='utf-8') as _f:
    exec(compile(_f.read(), _path, 'exec'), globals())
_base_run = run
SYSTEM += '\n- 손님이 가공 또는 조리된 육류를 명시적으로 요청하면, 상품 DB에서 요청한 가공 또는 조리 상태가 확인된 판매 가능 재고만 해당 요청의 pick 및 견적 후보에 넣는다. 생육과 가공·조리 상태가 확인되지 않는 상품은 해당 요청의 후보에서 제외한다. 조건을 확인할 수 있는 재고가 없으면 해당 품목을 missing에 넣고 재고가 없다고 답한다. 별도로 요청한 다른 품목은 계속 확인한다.'
def run(args, kit):
    return _base_run(args, kit)

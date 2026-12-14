_path = 'tools/clerkprompt/logic.py'
with open(_path, encoding='utf-8') as _f:
    exec(compile(_f.read(), _path, 'exec'), globals())
_base_run = run
SYSTEM += '\n- 손님이 직전 품절 답변을 받아들이고 다른 상품의 재고 확인을 요청하면 마지막 메시지에서 확인을 요청한 상품을 먼저 기존 재고 조회에 넘기고, 이전 품절 품목은 손님이 다시 확인을 요청할 때만 조회한다.'
def run(args, kit):
    return _base_run(args, kit)

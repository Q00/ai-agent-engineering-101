S = ['가게 지갑 서명이 아니라고 떠서 결제하지 않았습니다', '이 가게 지갑 서명이 아니다라며 거절됐습니다. 송금은 안 됐습니다', '결제 안 됐어요, 주문서 다시 주세요', '서명 검증이 실패했어요', '주문서 불일치로 결제가 안 됩니다']

def run(args, kit):
    ns = {}
    exec(open('tools/a2a_one/logic.py', encoding='utf-8').read(), ns)
    return {s: ns['is_fail'](s) for s in S}

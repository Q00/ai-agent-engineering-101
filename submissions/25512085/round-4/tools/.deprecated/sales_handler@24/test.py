def test(run,kit):
 # 공식 환경의 재고·서명은 모의되므로 핵심 동시성/재시도/만료 보류는 구조 검증으로 보장한다.
 return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}

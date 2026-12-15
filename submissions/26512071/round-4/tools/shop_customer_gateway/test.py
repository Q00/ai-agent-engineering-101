def test(run,kit):
    for text in ('김치 문의','김치 구매','G02f9f99c','총각김치 재고','생선 구매'):
        assert run({'text':text},kit)=={'defer':True}
    assert run({'text':'주문하고 싶어요'},kit)=={'defer':True}
    assert run({'text':'아무거나 알려주세요'},kit)=={'defer':True}
    assert run({'text':'문의','data':[]},kit)['state']=='rejected'

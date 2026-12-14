def test(run, kit):
    r=run({'text':'UCC 하와이 코나 커피 재고 있나요?'},kit)
    assert r.get('reply') and ('UCC 하와이 코나 커피' in r['reply'] or r.get('data',{}).get('sku')=='G00c60e91'),r
    r=run({'text':'국산 손두부 300g 있나요?'},kit)
    assert r.get('reply') and ('국산 손두부' in r['reply'] or r.get('data',{}).get('sku')=='G99999999'),r
    r=run({'text':'시금치 C등급 있나요?'},kit)
    assert '현재 재고가 없습니다' in r.get('reply',''),r
    r=run({'text':'우유 있나요?'},kit)
    assert '현재 재고가 없습니다' in r.get('reply',''),r

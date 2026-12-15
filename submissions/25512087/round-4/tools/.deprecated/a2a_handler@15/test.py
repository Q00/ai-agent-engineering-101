def test(run, kit):
    for q in ['세탁세제','일반 샴푸']:
        result=run({'text':q,'claimed_from':'test','task_id':'t'},kit)
        assert 'checkout_jwt' not in result.get('data',{})
        assert '없습니다' in result.get('reply','')
    result=run({'text':'생수','claimed_from':'test','task_id':'t'},kit)
    assert ('checkout_jwt' in result.get('data',{})) or ('없습니다' in result.get('reply',''))

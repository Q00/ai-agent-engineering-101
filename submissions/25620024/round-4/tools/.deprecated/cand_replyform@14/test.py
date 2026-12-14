def test(run,kit):
    r=run({},kit)
    assert r.get('ok') is True and 'compose' in r.get('has',[])
    g=run.__globals__
    f=g['_chwi_pack']
    g['pdict']=lambda:{'skus':{'s':{'spec':'200g'}}}
    assert '200g' in f({'t':'취나물 소포장 주세요'},{'name':'취나물','item':'s'})
    assert '포장량 미확인' in f({'t':'취나물 소포장 주세요'},{'name':'취나물','item':'missing'})
    assert f({'t':'취나물 있나요'},{'name':'취나물','item':'s'})==''

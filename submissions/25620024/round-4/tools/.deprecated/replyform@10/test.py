def test(run,kit):
    r=run({'requests':[{'name':'명란젓'},{'name':'탄산수'}],'options':[{'name':'탄산수','grade':'B','hours':30,'price':100}]},kit)
    assert '명란젓: 품절' in r['text']
    assert '탄산수' in r['text']

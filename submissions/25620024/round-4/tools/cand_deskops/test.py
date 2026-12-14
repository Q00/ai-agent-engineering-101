def test(run, kit):
    g=run.__globals__; apple=g['_apple']; pick=g['pick_reply']
    q={'thread':2,'text':'기존 답변'}
    p={'id':2,'role':'buyer','text':'사과 1kg 12시간 이상 못 구했어요'}
    line={'name':'사과 1kg','grade':'A','units':[{'hours':24,'price':12000}]}
    assert apple(q,[line],[p])['thread']==2
    assert not apple(q,[line],[dict(p,role='shop')])
    assert not apple(q,[dict(line,units=[])],[p])
    assert not apple(q,[dict(line,units=[{'hours':2,'price':12000}])],[p])
    assert not apple(q,[dict(line,grade='C')],[p])
    assert not apple(q,[line],[dict(p,text='사과 못 구했어요')])
    g['_trial_lines']=[line]; g['_trial_posts']=[p]
    assert pick([{'thread':1,'text':'기존'},q],set())['thread']==2
    assert pick([{'thread':1,'text':'기존'},q],{2})['thread']==1
    g['_trial_lines']=[]; g['_trial_posts']=[]
    assert pick([{'thread':1,'text':'기존'},q],set())['thread']==1
    assert run({},kit)['ok']

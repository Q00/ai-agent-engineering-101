def test(run, kit):
    g=run.__globals__
    pick=g['pick_reply']; eligible=g['_eligible']
    q={'thread':2,'text':'취나물 무침 200g A등급 남은 24시간','public':True,'public_text':'바로 먹는 취나물 반찬 200g A등급 12시간 이상 못 구했어요'}
    line={'name':'취나물 무침 200g','grade':'A','units':[{'unit':'u','hours':24}]}
    assert eligible(q,[line])
    assert not eligible(q,[{**line,'units':[]}])
    assert not eligible(q,[{**line,'units':[{'unit':'u','hours':2}]}])
    assert not eligible({**q,'public':False},[line])
    g['_candidate_live_lines']=[line]
    assert pick([{'thread':1,'text':'기존'},q],set())['thread']==2
    assert pick([{'thread':1,'text':'기존'},q],{2})['thread']==1
    g['_candidate_live_lines']=[]
    assert pick([{'thread':1,'text':'기존'},q],set())['thread']==1
    assert run({},kit)['ok']

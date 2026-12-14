def test(run, kit):
    r=run({'op':'list_unanswered_quote_followups','conversations':[{'thread':1,'quoted_at':1,'messages':[{'role':'customer','ts':1,'text':'질문'}]}]},kit)
    assert r['ok'] and r['count'] <= 3
    assert run({'op':'status'},kit)['delegated'] is True

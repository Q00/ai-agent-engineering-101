def test(run,kit):
    r=run({'text':'[아마-ZONE] 그릭요거트 B 8,443크레딧','key':'regular'},kit)
    assert r.get('text','').find('400g×2개')>=0
    r=run({'text':'안내만 있습니다.','key':'regular'},kit)
    assert r.get('ok') is False

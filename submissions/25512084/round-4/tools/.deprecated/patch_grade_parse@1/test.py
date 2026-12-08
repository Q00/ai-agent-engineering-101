def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert isinstance(r,dict),r
    assert 'found' in r and 'compile_error' in r,r
    # 부정문맥 등급 제외 검증용 프리뷰(패치 후 파일과 동일 규칙)
    assert r['ok'] in (True,False)

def test(run,kit):
 r=run({'text':'테스트 게시글','refs':[]},kit); assert r.get('skipped') or r.get('status') in (200,201,429)

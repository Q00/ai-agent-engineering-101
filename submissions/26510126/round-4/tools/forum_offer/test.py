def test(run,kit):
 text='정정합니다. 김치는 만료되어 판매하지 않습니다.'
 r=run({'correction':text},kit)
 assert r['text']==text
 assert 'error' in run({'correction':True},kit)

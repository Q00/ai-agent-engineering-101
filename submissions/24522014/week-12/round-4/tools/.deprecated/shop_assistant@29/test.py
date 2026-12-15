def test(run,kit):
 r=run({'text':'칫솔 세트 재고 있나요','history':['시금치 있나요']},kit)
 assert not str(r.get('reply','')).startswith('시금치')
 assert '칫솔' not in str(r.get('reply','')) or '없습니다' in str(r.get('reply',''))
 r2=run({'text':'소파 얼마인가요'},kit)
 assert isinstance(r2,dict)
 return True

def test(run,kit):
 r=run({'text':'g00c60e91 구매할게요'},kit); assert r.get('defer') or r.get('state')=='completed'
 r=run({'text':'이거 사고 싶어요'},kit); assert r.get('defer') is True

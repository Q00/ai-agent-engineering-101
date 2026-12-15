def test(run,kit):
 o=run({'text':'소파 결제할게요'},kit)
 assert isinstance(o,dict) and 'reply' in o
 if any(w in o['reply'] for w in ['소파','마감가']): assert 'checkout_jwt' in o.get('data',{})
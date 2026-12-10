def test(run,kit):
 import os,json
 for p in ['test_state.json','test_ledger.jsonl']:
  try: os.remove(p)
  except: pass
 r=run({'text':'쌀 살게요','context_id':'a'},kit); assert 'checkout_jwt' not in (r.get('data') or {})
 r=run({'text':'쌀 살게요','context_id':'a'},kit); assert 'checkout_jwt' in (r.get('data') or {})
 r=run({'text':'결제는 보류','context_id':'c'},kit); assert 'checkout_jwt' not in (r.get('data') or {})
 r=run({'text':'쌀 살게요','context_id':'b'},kit); assert 'checkout_jwt' not in (r.get('data') or {})
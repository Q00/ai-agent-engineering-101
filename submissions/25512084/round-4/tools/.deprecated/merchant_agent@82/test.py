def test(run,kit):
 import importlib.util
 spec=importlib.util.spec_from_file_location('merchant79','tools/.deprecated/merchant_agent@79/logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 assert callable(m.run)
 r=run({'text':'결제서 발급하지 마세요'},kit)
 assert 'data' not in r and r['state']=='input_required'
 r=run({'text':'취나물 중량'},kit)
 assert '확인할 수 없습니다' in r['reply']

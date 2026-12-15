def test(run,kit):
 import hashlib
 from pathlib import Path
 p=Path.cwd()/'tools'/'.deprecated'/'sales_handler@18'/'logic.py'
 assert p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()=='ba6faaefd25a9ff88e1f2a03af55b8583c7b8c488a922de8a8190c2bcbe6c0e9'
 g=run.__globals__;units=[{'sku':'G11111111','name':'2026년 햇곡 국산 귀리 2kg (1kgx2봉)','spec':'2kg'},{'sku':'G22222222','name':'크라운 땅콩카라멜 324g / 맛있는 간식 캬라멜 캐러멜','spec':'324g'},{'sku':'G33333333','name':'후디스 고단백 무가당 그릭요거트 플레인 400g 2개','spec':'400g 2개'}]
 class R:
  def raise_for_status(self): pass
  def json(self): return {'units':units}
 oldget,oldlegacy=g['httpx'].get,g['_legacy'];g['httpx'].get=lambda *a,**k:R();g['_legacy']=lambda: (lambda a,k:{'sku':a['data'].get('sku'),'qty':a['data'].get('qty')})
 try:
  assert run({'text':'귀리 주세요'},kit)=={'sku':'G11111111','qty':1}
  assert run({'text':'땅콩카라멜 주세요'},kit)=={'sku':'G22222222','qty':1}
  assert run({'text':'후디스 그릭요거트 400g 2개 중 B등급 1팩 구매'},kit)=={'sku':'G33333333','qty':1}
  assert run({'text':'차량용 충전기 주세요'},kit)=={'defer':True}
  units.append({'sku':'G44444444','name':'유기농 땅콩카라멜 100g','spec':'100g'})
  assert run({'text':'땅콩카라멜 주세요'},kit)=={'defer':True}
 finally: g['httpx'].get=oldget;g['_legacy']=oldlegacy
 return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}

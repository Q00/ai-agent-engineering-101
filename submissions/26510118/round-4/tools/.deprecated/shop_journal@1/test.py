def test(run,kit):
 x=run({'op':'record','kind':'owner_decision','text':' 48시간 후 현재 등급 공개 ','facts':{'required_grade':'A'}},kit)
 assert x['ok'] and x['entry']['text']=='48시간 후 현재 등급 공개' and not x['persisted']
 assert not run({'op':'record','kind':'unknown','text':'x'},kit)['ok']
 assert not run({'op':'record','kind':'snapshot','text':'x','facts':{'a':'a'*5000}},kit)['ok']
 g=run.__globals__;old_tail=g['tail'];old_d=g['D']
 class FakePath:
  def __truediv__(self,name):return self
  def read_text(self,encoding):return '{"fixed":{"minimum_cash":1000000,"warranty_hours":72},"adjustable":{"stock_cost_cap":2000000,"display_min_retail":100000,"inquiry_min_retail":40000,"haggle_pct":80}}'
 try:
  g['D']=FakePath();g['tail']=lambda p,n:[x['entry']] if n==40 else [{'q':'냉장고','budget':650000}]
  b=run({'op':'brief'},kit)
  assert b['journal']['owner_decision']['text'].startswith('48') and b['inquiries_recent'][0]['q']=='냉장고' and b['policy']['warranty_hours']==72
 finally:g['D']=old_d;g['tail']=old_tail

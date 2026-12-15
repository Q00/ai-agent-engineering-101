def test(run,kit):
 import json,os,hashlib
 g=run.__globals__; evaluate=g['evaluate']
 actual=run({'op':'check'},kit)
 assert actual['ok'] and not actual['problems'],actual
 valid={'items':[{'sku':'G1234abcd','kind':'정식','target':1,'expected_price':100,'status':'active'}],'never_buy':[]}
 bad={'items':[{'sku':'bad','kind':'정식','target':4,'expected_price':100,'status':'active'},{'sku':'G1234abcd','kind':'시험','target':1,'expected_price':100,'status':'active'}],'never_buy':['G1234abcd']}
 r=evaluate(bad,{'adjustable':{'restock_targets':{}}},100)
 assert not r['ok'] and len(r['problems'])>=3,r
 r=evaluate(valid,{'adjustable':{'restock_targets':{}}},100)
 assert not r['same'] and 'G1234abcd' in r['diff'],r
 paths=['data/tables/stock.json','data/meta/changes.jsonl']
 def digest(p):
  return hashlib.sha256(open(p,'rb').read()).hexdigest() if os.path.exists(p) else None
 before=[digest(p) for p in paths]
 oldload=g['load']; oldexists=g['os'].path.exists
 def mockload(p):
  if p==g['STOCK']:return {'items':[],'never_buy':[],'updated_at':1}
  if p==g['POLICY']:return {'adjustable':{'restock_targets':{}}}
  if p==g['EDIT']:return dict(valid,updated_at=2)
  return oldload(p)
 def mockexists(p):return True if p==g['EDIT'] else oldexists(p)
 try:
  g['load']=mockload;g['os'].path.exists=mockexists
  r=run({'op':'import','dry_run':True},kit)
  assert r['ok'] and r['dry_run'] and not r['imported'],r
 finally:g['load']=oldload;g['os'].path.exists=oldexists
 assert before==[digest(p) for p in paths]
 return {'actual_ok':True,'invalid_cases':True,'diff':True,'dry_run_no_write':True}

def test(run,kit):
 a={'price':3300,'_src':"GRADE_CAP={('g02f9f99c','c'):4700,('g02f9f99c','b'):8400}", '_inv':{'units':[{'sku':'G02f9f99c','grade':'C','list_price':14500,'expires_at':4500}]},'_now':1000}
 r=run(a,kit);assert r['previous']==4700 and r['price']==3300 and r['estimated_net']==3057 and not r['updated']
 for e in [900,100000]:
  a['_inv']['units'][0]['expires_at']=e
  try: run(a,kit)
  except ValueError:pass
  else:raise AssertionError('bad expiry accepted')
 a['_inv']['units'][0].update(expires_at=4500,grade='B')
 try: run(a,kit)
 except ValueError:pass
 else:raise AssertionError('wrong grade accepted')

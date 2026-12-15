def test(run,kit):
 import time
 def U(u):return {'sku':'s','name':'시금치','kind':'food','cost':2000,'grade':'A','unit':u,'expires_at':time.time()+86400,'supplied_at':time.time()-3600,'list_price':5000}
 L=[U('u1'),U('u2')]
 class R:
  def json(s):return {'units':L}
 G=run.__globals__
 G['httpx']=type('X',(),{'get':staticmethod(lambda *a,**k:R())})
 kit.token=lambda r:'x';kit.sign_jwt=lambda p,r:p['unit'];kit.sign=lambda p,r:'s'
 st={};G['load_res']=lambda:dict(st);G['save_res']=lambda d:st.update(d)
 G['open']=lambda *a,**k:(_ for _ in()).throw(Exception())
 A={'text':'시금치 살게요','claimed_from':'A','history':[]};B=dict(A,claimed_from='B')
 a1=run(A,kit);b1=run(B,kit);a2=run(A,kit)
 assert a1['data']['checkout_jwt']=='u1' and b1['data']['checkout_jwt']=='u2' and a2['data']['checkout_jwt']=='u1'
 assert not run(dict(A,claimed_from='C'),kit).get('data')
 assert not run(dict(A,text='시금치 100에 살게요',claimed_from='D'),kit).get('data')

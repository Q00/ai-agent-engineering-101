import json,os,tempfile,hashlib,base64
class R:
 def __init__(self,c,j):self.status_code=c;self.content=json.dumps(j,separators=(',',':')).encode()
class H:
 def post(self,*a,**k):return R(200,{})
 def get(self,*a,**k):return type('X',(),{'json':lambda s:{'credit_wei':'1000000000000000','units':[]}})()
def test(run,kit):
 old=run.__globals__['P']; d=tempfile.mkdtemp();run.__globals__['P']=d
 try:
  x=run({'mode':'execute','sku':'Ge21123c','qty':1,'go':True,'mandate_id':'owner-recurrent-restock-100-v1','max_tokrw':100,'demand_proof_sha256':'x'},kit)
  assert x['status']=='blocked'
  x=run({'mode':'quote','sku':'bad','qty':1},kit);assert x['status']=='blocked'
 finally:run.__globals__['P']=old
import base64,json

def test(run,kit):
 assert run({},kit)=={'verified':False,'price':None,'name':None}
 g=run.__globals__
 old=(g['_state'],g['_get'])
 from eth_account import Account
 from eth_account.messages import encode_defunct
 a=Account.create(); shop='kimchyoungman'; cert={'sku':'G0026722f','unit':'u-668328692249','shop':shop,'grade':'A'}; wrapper={'cert':cert,'sig':'fixture'}
 p={'id':shop,'shop':shop,'item':'G0026722f','unit':'u-668328692249','task':'q4','price':4500,'currency':'credits','claim':'A','warranty_hours':0,'shop_url':'https://fixed.example','cert':wrapper}
 h={'alg':'EIP191','typ':'JWT'}
 def b(x): return base64.urlsafe_b64encode(json.dumps(x,separators=(',',':')).encode()).decode().rstrip('=')
 hp=b(h)+'.'+b(p); tok=hp+'.'+base64.urlsafe_b64encode(Account.sign_message(encode_defunct(text=hp),a.key).signature).decode().rstrip('=')
 invu={'unit':'u-668328692249','sku':'G0026722f','list_price':4500,'grade':'A','cert':wrapper,'name':'fixture'}
 g['_state']=lambda:{'reservations':{'q4':{'state':'SIGNED','jwt':tok,'payload':p}}}
 g['_get']=lambda k,path: ({'units':[invu]} if path.endswith('inventory') else {'credit_wei':'1'})
 class F:
  testing=False; shop_url='https://fixed.example'
  def address(self,r): return a.address
  def token(self,r): return 'x'
 assert run({},F())=={'verified':True,'price':4500,'name':'fixture'}
 g['_state'],g['_get']=old

import base64,json,httpx
E={'item':'G0026722f','unit':'u-668328692249','task':'sales-one-unit-20261124-v1','credits':4500,'grade':'A','warranty':0}
def _get(k,p):
 f=globals().get('mockHTTP')
 return f(p) if f else httpx.get(k.market+p,timeout=10).json()
def validate(k):
 o=_get(k,'/api/shops/kimchyoungman/offer'); j=o['jwt']; p=o['payload']
 if j.count('.')!=2 or o.get('pubkey') is None: raise ValueError('offer')
 h,b,s=j.split('.'); hd=base64.urlsafe_b64decode(h+'==').decode(); bd=base64.urlsafe_b64decode(b+'==').decode()
 if hd!='{"alg":"EIP191","typ":"JWT"}' or json.loads(bd)!=p: raise ValueError('jwt')
 if p.get('name')!='살림맞춤' or p.get('shop_url')!=k.shop_url: raise ValueError('identity')
 for a,v in E.items():
  if p.get(a)!=v: raise ValueError(a)
 u=next((x for x in _get(k,'/api/shops/kimchyoungman/inventory').get('units',[]) if x.get('unit')==E['unit']),None)
 if not u or any(u.get(a)!=v for a,v in [('item',E['item']),('list_price',E['credits']),('grade',E['grade'])]) or not u.get('cert'): raise ValueError('inventory')
 sh=_get(k,'/api/shops/kimchyoungman')
 if sh.get('name')!='kimchyoungman' or sh.get('url')!=k.shop_url or not sh.get('pubkey'): raise ValueError('shop')
 c=_get(k,'/api/chain'); q=c.get('credit_wei')
 if not isinstance(q,int) or q<=0: raise ValueError('scale')
 return {'jwt':j,'payload':p,'unit':u,'credit_wei':q}
def run(args,kit):
 try:
  x=validate(kit); return {'verified':True,'name':x['payload']['name'],'price':{'credits':x['payload']['credits'],'credit_wei':x['credit_wei']}}
 except Exception as e:return {'verified':False,'reason':str(e)}

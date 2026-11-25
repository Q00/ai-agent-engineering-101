import httpx,time,uuid,math

def issue(a,k,u,now):
 p=a['price']; x=a['extra_cost']; c=u['cost']
 if type(p)!=int or p<=0 or not math.isfinite(x) or x<0 or c<=0: raise ValueError('invalid economics')
 r=p-p//100-210
 if r<=c+x: raise ValueError('not profitable')
 if u['kind']=='food':
  h=a['min_hours']; e=u['expires_at']
  if not math.isfinite(h) or h<0 or e<=now+h*3600+120: raise ValueError('insufficient verified shelf life')
 elif u['kind']!='goods': raise ValueError('unknown kind')
 i=uuid.uuid4().hex
 payload=dict(id=i,shop=k.name,shop_url=k.shop_url,item=u['sku'],price=p,task=i,currency='credits',iat=int(now),unit=u['unit'],warranty_hours=0)
 if u.get('cert'): payload['cert']=u['cert']
 return {'checkout_jwt':k.sign_jwt(payload,'shop'),'sku':u['sku'],'price':p,'net_profit':r-c-x,'grade':u['grade'],'expires_at':u.get('expires_at')}

def run(args,kit):
 response=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
 response.raise_for_status()
 matches=[u for u in response.json()['units'] if u['unit']==args['unit']]
 if len(matches)!=1: raise ValueError('unit not in inventory')
 return issue(args,kit,matches[0],time.time())
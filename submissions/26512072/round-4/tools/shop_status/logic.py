import httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 if r.status_code!=200: return {'status':r.status_code,'body':r.text}
 d=r.json(); units=d.pop('units',[]); groups={}
 for u in units:
  s=u['sku']; g=groups.setdefault(s,{'sku':s,'name':u['name'],'list_price':u['list_price'],'count':0,'costs':[],'grades':{},'expires_at':[]})
  g['count']+=1; g['costs'].append(u['cost']); grade=u.get('grade'); g['grades'][str(grade)]=g['grades'].get(str(grade),0)+1
  if u.get('expires_at') is not None: g['expires_at'].append(u['expires_at'])
 for g in groups.values():
  g['cost_min']=min(g['costs']); g['cost_max']=max(g.pop('costs')); g['expires_at']=sorted(set(g['expires_at']))
 d['inventory']=list(groups.values()); return {'status':r.status_code,'body':d}

CLEAR={('G9718023b',1681498):(1200000,1600000)}
if getattr(globals().get('bounds'),'__name__','')!='clear_bounds':_prev_bounds=globals().get('bounds')
def clear_bounds(u,p,t):
 v=_prev_bounds(u,p,t) if _prev_bounds else None
 x=CLEAR.get((u.get('sku'),u.get('cost')))
 if x and v and x[0]<=x[1]<=u.get('list_price',0):return x
 return v
bounds=clear_bounds
def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}

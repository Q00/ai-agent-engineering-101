BSTEP=((259200,70,60),(10**9,60,50))
def b_pct(u,t):
 a=u.get('supplied_at') if isinstance(u,dict) else None
 if u.get('grade')!='B' or u.get('kind')=='food' or u.get('expires_at') or type(a) not in (int,float) or t-a<172800:return None
 return next((x[1],x[2]) for x in BSTEP if t-a<x[0])
def bstep_bounds(u,p,t):
 v=_prev_bounds7(u,p,t);s=b_pct(u,t)
 if v and s:r=u['list_price'];return min(v[0],(r*s[1]+99)//100),min(v[1],r*s[0]//100)
 return v
def bstep_fp(u,p,t):
 n=_prev_fp2(u,p,t);s=b_pct(u,t)
 return min(n,u['list_price']*s[0]//100) if n and s else n
g=globals()
if 'bounds' in g and g['bounds'].__name__!='bstep_bounds':_prev_bounds7=g['bounds'];bounds=bstep_bounds
if 'first_price' in g and g['first_price'].__name__!='bstep_fp':_prev_fp2=g['first_price'];first_price=bstep_fp
def run(args,kit):return {'ok':False,'error':'library: shop_response and shop_publicity load this file'}

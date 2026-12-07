C_PCT=(40,50);C_LATE=(25,30);C_FROM=1796619805
CNOTE='C등급은 저희 창고에 보관하는 동안 등급이 내려간 상품이라 정가의 절반 이하로 드립니다. A등급보다 고장 날 가능성이 높아, 72시간 안에 고장 나면 전액 환불해 드립니다.'
if getattr(globals().get('bounds'),'__name__','')!='c_bounds':_prev_bounds3=globals().get('bounds')
if getattr(globals().get('_core'),'__name__','')!='c_core':_prev_core2=globals().get('_core')
def c_pct(u,t):return C_LATE if t-max(u['supplied_at']+345600,C_FROM)>=86400 else C_PCT
def c_bounds(u,p,t):
 v=_prev_bounds3(u,p,t) if _prev_bounds3 else None
 if v and u.get('grade')=='C':r=u['list_price'];lo,hi=c_pct(u,t);return (r*lo+99)//100,r*hi//100
 return v
def c_core(a,k):
 y=_prev_core2(a,k)
 if isinstance(y,dict) and isinstance(y.get('reply'),str) and '현재 C등급' in y['reply'] and CNOTE not in y['reply']:y=dict(y,reply=y['reply']+'\n'+CNOTE)
 return y
bounds=c_bounds
_core=c_core
def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}

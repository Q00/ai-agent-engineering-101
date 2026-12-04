import re
DINING_SET=r'식탁\s*(?:과|와|이랑|랑|·|,|/|\+|및|하고)?\s*(?:식탁용?\s*)?의자|식탁\s*세트|식탁만|식탁을|식탁이|식탁\s*하나'
OUR_NAMES=r'클라우드백|t800|지누스|삼성|lg|엘지|장인가구|파로마|메가\s*tv|캐리어|디오스|싸이킹|g[0-9a-f]{8}'
NO_TABLE=('식탁·의자 세트: 시장 카탈로그에 식탁(테이블)과 식탁 세트가 없어 어느 가게도 팔 수 없습니다. 저희가 파는 의자는 '
          '사무용 메쉬 의자 한 종류라 식탁 세트를 대신하지 못합니다. 다른 가전·가구가 필요하시면 품목을 따로 말씀해 주세요.')
CAP={'G4e4eabdb':558140}
if getattr(globals().get('bounds'),'__name__','')!='tuned_bounds':_prev_bounds2=globals().get('bounds')
if getattr(globals().get('_core'),'__name__','')!='tuned_core':_prev_core=globals().get('_core')
def tuned_bounds(u,p,t):
 v=_prev_bounds2(u,p,t) if _prev_bounds2 else None
 c=CAP.get(u.get('sku'))
 if v and c:return v[0],max(v[0],min(v[1],c))
 return v
def dining_only(a):
 if not isinstance(a,dict) or not isinstance(a.get('text'),str):return False
 d=a.get('data');t=a['text'].casefold()
 if isinstance(d,dict) and d.get('sku'):return False
 return '식탁' in t and re.search(DINING_SET,t) is not None and not re.search(OUR_NAMES,t)
def tuned_core(a,k):
 if not dining_only(a):return _prev_core(a,k)
 first=shop_intake(a)
 return first if first is not None else dict(reply=NO_TABLE,state='completed')
bounds=tuned_bounds
_core=tuned_core
def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}

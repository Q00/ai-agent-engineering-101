import re
from logic import update,V

def test(run,kit):
 x=dict(version=1,patterns={'buy':'사겠'},msg={'ask':'문의'},cases=[['old','기존']]);update(x);update(x)
 assert x['version']==3 and x['cases']==[['old','기존']]+V and x['msg']['ask']=='문의'
 assert re.search(x['patterns']['buy'],V[0][1]) and re.search(x['patterns']['delivery'],V[1][1])
 assert not re.search(x['patterns']['delivery'],'냉장고 298L, 배송·설치 포함 90만 원')
 assert x['faq_invoice']=='결제서를 보내 드렸으니 그대로 쓰시면 됩니다'
 for kind,s in x['case9']:assert re.search(x['faq'][kind][0],s,re.I)
 assert len(x['case9'])==3

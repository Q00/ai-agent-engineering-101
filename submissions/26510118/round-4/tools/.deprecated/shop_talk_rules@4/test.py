import copy,re
from logic import update,V,PAT,CASE10

def test(run,kit):
 x=dict(version=1,patterns={'buy':'사겠'},msg={'ask':'문의'},cases=[['old','기존']]);update(x);y=copy.deepcopy(x);assert update(x)==y
 assert x['version']==4 and x['cases']==[['old','기존']]+V and x['msg']['ask']=='문의'
 assert re.search(x['patterns']['buy'],V[0][1]) and re.search(x['patterns']['delivery'],V[1][1])
 assert not re.search(x['patterns']['delivery'],'냉장고 298L, 배송·설치 포함 90만 원')
 for kind,s in x['case9']:assert re.search(x['faq'][kind][0],s,re.I)
 assert len(x['case9'])==3 and re.search(PAT['invoice_req'],CASE10['buy']) and not re.search(PAT['invoice_req'],CASE10['terms'])
 for s in (CASE10['buy'],CASE10['terms']):assert re.search(PAT['refund_terms'],s) and re.search(PAT['replacement'],s) and not re.search(PAT['report'],s)
 for s in CASE10['problems']:assert re.search(PAT['report'],s)

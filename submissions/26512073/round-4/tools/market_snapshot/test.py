
from unittest.mock import patch
import httpx
def test(run,kit):
    rows=[{'sku':'G58b20aad','name':'LG G4 27G411BW 27-inch monitor','category':'Monitors'},
          {'sku':'G11111111','name':'Samsung DV90TA040TE dryer','category':'Washing machines/dryers'},
          {'sku':'G22222222','name':'Other monitor','category':'Monitors'}]
    search=run.__globals__['filtered']
    assert search(rows,'LG G4 27G411BW monitor')[0]['sku']=='G58b20aad'
    assert search(rows,'27g411bw')[0]['sku']=='G58b20aad'
    assert search(rows,'G58B20AAD')[0]['sku']=='G58b20aad'
    assert search(rows,'washing machine')==[]
    assert len(search(rows,'monitor'))==2
    def send(client,request,**kwargs):
        assert request.method=='GET' and request.url.path=='/api/catalog'
        assert 'authorization' not in request.headers
        return httpx.Response(200,json=rows,request=request)
    with patch.object(httpx.Client,'send',send):
        result=run({'kind':'catalog','match':'LG G4 27G411BW monitor'},kit)
        assert len(result['data'])==1 and result['catalog_search']['match_count']==1
    return {'model_number_search':'passed','no_category_substitution':True,'live_network':0}

import httpx

def test(run,kit):
    class Response:
        status_code=200
        def json(self):
            return {'inventory':[{'unit_id':'u1','sku':'s1','item':'둥굴레차','name':'둥굴레차','grade':'B','price':1200,'shelf_life':'7일'},{'unit_id':'u2','sku':'s2','item':'섬유유연제','name':'섬유유연제','grade':'A','price':3000,'shelf_life':'30일'},{'unit_id':'u3','sku':'s3','item':'손질 가자미 특대 4~6미','name':'손질 가자미 특대 4~6미','grade':'C','price':1018,'shelf_life':'오늘','time_sale':True},{'unit_id':'u4','sku':'s4','item':'새청무쌀 5kg','name':'새청무쌀 5kg','grade':'B','price':9000,'shelf_life':'180일'}]}
    old_get=httpx.get; httpx.get=lambda *a,**k: Response()
    class Kit:
        market='https://market.ourolabs.ai'
        def token(self,role): return 'token'
        def sign_jwt(self,payload,role): return 'signed'
    try:
        result=run({'text':'둥굴레차와 섬유유연제','context_id':'mix'},Kit()); assert result['state']=='completed' and len(result['data']['checkouts'])==2
        result=run({'text':'계란 10구는 필요없고 둥굴레차','context_id':'mix'},Kit()); assert result['state']=='completed' and len(result['data']['checkouts'])==1
        result=run({'text':'둥굴레차','context_id':'mix'},Kit()); assert result['state']=='completed' and len(result['data']['checkouts'])==1
        result=run({'text':'새청무쌀 5kg','context_id':'rice'},Kit()); assert len(result['data']['checkouts'])==1
        result=run({'text':'손질 가자미 특대 4~6미','context_id':'sale'},Kit()); assert len(result['data']['checkouts'])==1
        result=run({'text':'무관한 요청','context_id':'new'},Kit()); assert result['state']=='input_required'
        class Broken: market='https://market.ourolabs.ai'
        result=run({'text':'둥굴레차','context_id':'broken'},Broken()); assert isinstance(result,dict) and 'reply' in result
    finally: httpx.get=old_get

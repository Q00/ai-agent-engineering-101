import httpx, time
class R:
    def json(self): return {'units':[{'unit':'u1','name':'총각김치 2kg','list_price':5000,'grade':'A','expires_at':time.time()+3600}]}
def test(run,kit):
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'김치 조금'},kit); assert '총각김치' in x['reply']; assert x['state']=='completed'
    finally: httpx.get=old

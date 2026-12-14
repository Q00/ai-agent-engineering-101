from logic import live_orders,first

def test(run,kit):
    account='0x'+'1'*40
    join={'kind':'join','seq':1,'round':4,'ts':90,'data':{'role':'buyer','pubkey':account,'name':'buyer'}}
    old={'kind':'order','seq':2,'round':4,'ts':80,'data':{'buyer':'buyer','expires':170}}
    valid={'kind':'order','seq':3,'round':4,'ts':201,'data':{'buyer':'buyer','expires':801}}
    tomorrow={'kind':'order','seq':4,'round':4,'ts':215,'data':{'buyer':'buyer','expires':815}}
    assert live_orders([join,old,valid,tomorrow],account,199,203)==[801]
    assert not live_orders([join,valid],account.upper(),199,203)
    assert first(1,50,lambda n:n>=20)==20
    assert 'expired' in run({},kit)['contract']

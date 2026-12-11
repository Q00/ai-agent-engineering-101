def test(run,kit):
    card=run({'units':[{'sku':'Gabcdef12','grade':'A','list_price':1200}]},kit)
    assert card['skills'][0]['examples']==[{'text':'Gabcdef12 A등급 1,200원 구매'}]
    empty=run({'units':[]},kit)
    assert empty['skills'][0]['examples']==[]

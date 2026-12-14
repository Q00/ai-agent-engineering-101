from logic import proposals

def test(run,kit):
    sku='G045659e8'
    good={'sold':4,'bought':36,'expired':2,'ab':0,'mixed_rejections':0,'market':20,
          'shelf_hours':72,'net_24h_credits':102000}
    assert proposals({sku:5},{sku:good},0,100,True,{},3)==[]
    for expired,net,want in ((3,0,None),(4,1,None),(4,0,4),(4,None,None)):
        result=proposals({sku:5},{sku:{**good,'expired':expired,'net_24h_credits':net}},0,100,True,{},3)
        assert (result[0]['to'] if result else None)==want
    high={**good,'expired':0,'review_stockout_complete':True,'review_stockout_buyers':3}
    result=proposals({sku:5},{sku:high},0,100,True,{},3)
    assert result[0]['to']==6 and result[0]['rule']=='review_stockout'
    assert proposals({sku:5},{sku:high},0,100,True,{},4)==[]

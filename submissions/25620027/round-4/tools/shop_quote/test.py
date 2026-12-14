from logic import owner_limit, validated

def test(run, kit):
    unit = {'sku':'Gab7c8b3d','grade':'B','list_price':12500,'status':'stock'}
    rows = [{'sku':'Gab7c8b3d','grade':'A','price':9190},
            {'sku':'Gab7c8b3d','grade':'B','price':7490},
            {'sku':'Gab7c8b3d','grade':'C','price':3300,'approved_below_cost':True}]
    raw = {'floor':7100,'price':10091,'grade_ceiling':9190,'grade_eligible':True}
    output = owner_limit(unit,raw,rows)
    assert output['price']==output['grade_ceiling']==7490 and output['grade_eligible']
    conflict = owner_limit(unit,{**raw,'floor':7850},rows)
    assert conflict['floor']==7850 and conflict['grade_ceiling']==7490 and not conflict['grade_eligible']
    assert owner_limit(unit,{**raw,'price':7400},rows)['price']==7400
    assert owner_limit({**unit,'sku':'G12345678'},raw,rows)==raw
    assert validated({**unit,'grade':'C'},raw,rows)['price']==3300

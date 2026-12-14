from logic import scanner_options
def test(run,kit):
    sku='G11111111'
    item={'sku':sku,'sale_median':10000,'shelf_hours':48,'market_sales_6h':6,'margin':.12}
    report={'observed_at':1000,'new_candidates':[item]}
    stock=[{'sku':sku,'status':'stock','grade':'C','expires_at':2000}]
    assert not scanner_options(report,set(),stock,set(),{},1000,1)
    item['shelf_hours']=720
    assert scanner_options(report,set(),stock,set(),{},1000,1)[0]['qty']==2
    assert not scanner_options(report,{sku},stock,set(),{},1000,1)
    assert run({},kit)['shared_cap_credits']==30000

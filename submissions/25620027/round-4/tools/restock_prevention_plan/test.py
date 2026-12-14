from logic import cap_queues, target_limit
def test(run,kit):
    sku='G11111111'; excluded='G22222222'; now=36000
    orders={'confirmed':[(excluded,1)],'floor':[(sku,3)],'regular':[(excluded,2)],
      'trial':[(excluded,2)],'demand':{excluded:{'qty':2}},'plan':[(sku,3),(excluded,5)],
      'public':[],'catalog':[{'sku':sku,'kind':'food','shelf_hours':24}]}
    stock=[{'sku':sku,'unit':'soon','expires_at':now+86399,'grade':'C'},
           {'sku':sku,'unit':'later','expires_at':now+86400,'grade':'C'}]
    cut=cap_queues(orders,stock,{sku:5},{},now,{'mine'},{sku:0},{excluded})
    assert orders['plan']==[(sku,1)] and not orders['demand']
    assert cut[1]['short_c_ignored']==1 and cut[1]['live_stock']==1

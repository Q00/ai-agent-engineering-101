from logic import candidates, ranked_sales

def test(run,kit):
    tofu={'sku':'G11111111','unit':'u1','grade':'B','kind':'food','expires_at':2000,'name':'두부','category':'두부'}
    chives={**tofu,'sku':'G22222222','unit':'u2','name':'부추','category':'부추'}
    rice={**tofu,'sku':'G33333333','unit':'u3','name':'쌀','category':'쌀'}
    card={'top3_skus':[rice['sku'],chives['sku'],tofu['sku']],'comment':{'next_reco':[]}}
    assert [u['sku'] for u in candidates([tofu,chives,rice],card,[],'찌개',{chives['sku']})]==[tofu['sku'],rice['sku']]
    assert ranked_sales([[1,900,tofu['sku'],'B',100,'old-shop/'],[2,900,rice['sku'],'C',100,'old-shop']],
                         {'old-shop'},1000)==[tofu['sku']]
    assert run({},kit)['mode']

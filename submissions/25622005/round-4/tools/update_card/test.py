def test(run,kit):
 p=[{'sku':'same','품목':'천연암반수로키운 꼬불이 콩나물 1kg','등급':'B','가격':900},{'sku':'same','품목':'천연암반수로키운 꼬불이 콩나물 1kg','등급':'B','가격':800},{'sku':'y','품목':'[브랜드] 후디스 그릭요거트 400g','등급':'A','가격':700}]+[{'sku':'c'+str(i),'품목':'크리넥스 '+str(i)+'겹 데코 소프트','등급':'C','가격':300+i,'원가':100+i} for i in range(9)]
 r=run({'test_prices':p},kit)
 assert r['ok'] and r['count']==10 and r['ab']==2 and r['c']==8
 assert sum(x['item'].startswith('콩나물') for x in r['products'])==1
 assert any(x['item'].startswith('그릭요거트') for x in r['products'])
 assert r['products'][2]['price']==308
 assert len({x['item'] for x in r['products']})==len(r['products'])
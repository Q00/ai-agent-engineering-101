def test(run,kit):
 now=100000
 p={'rice':{'short':'새청무 쌀 5kg','words':['쌀'],'price':{'A':18300,'C':15300},'shelf_hours':720},'yog':{'short':'요거트','words':['요거트'],'price':{'A':9300},'shelf_hours':96}}
 u=[{'unit':'1','sku':'rice','grade':'A','expires_at':now+100000},{'unit':'2','sku':'rice','grade':'C','expires_at':now+90000},{'unit':'3','sku':'yog','grade':'C','expires_at':now+90000},{'unit':'4','sku':'old','name':'두유','grade':'C','expires_at':now+90000,'list_price':10000}]
 f={'now':now,'plan':p,'units':u}
 r=run({'fixture':f},kit);assert r['text'].startswith('마을곳간(jiseokkk): ');assert '새청무 쌀 5kg A 18,300·C 15,300' in r['text'][:160];assert '요거트' not in r['text'];assert '알뜰: 두유 C' in r['text'][160:];assert r['front_length']<=160
 f['holds']={'1':{'until':now+20}};r=run({'fixture':f},kit);assert '새청무 쌀 5kg C 15,300' in r['text']
 f['holds']['2']={'until':now+20};assert not run({'fixture':f},kit)['posted']

def test(run,kit):
 now=100000
 plan={'rice':{'short':'새청무 쌀 5kg','words':['쌀'],'price':{'A':18300,'B':17900},'shelf_hours':1000},'yog':{'short':'그릭요거트 400g×2','words':['요거트'],'price':{'A':8900},'shelf_hours':168}}
 units=[{'unit':'1','sku':'rice','grade':'B','expires_at':now+100000},{'unit':'2','sku':'yog','grade':'A','expires_at':now+84*3600},{'unit':'3','sku':'old','name':'두유 80팩','grade':'C','expires_at':now+50*3600,'list_price':10000}]
 f={'now':now,'plan':plan,'units':units,'holds':{},'requests':[{'at':now-10,'word':'요거트'}]}
 r=run({'fixture':f},kit);assert r['front_length']<=160 and r['text'].startswith('마을곳간: 새청무');assert 'C ' not in r['text'][:160];assert '알뜰:' in r['text'][160:];assert '8,900(84h)' in r['text']
 f['holds']={'1':{'until':now+20}};r=run({'fixture':f},kit);assert '새청무' not in r['text']
 f['holds']['2']={'until':now+20};assert not run({'fixture':f},kit)['posted']

def test(run,kit):
 now=100000
 p={'rice':{'short':'새청무 쌀 5kg','words':['쌀'],'price':{'A':18300,'C':15300},'shelf_hours':720},'yog':{'short':'요거트','words':['요거트'],'price':{'A':9300,'B':8300},'shelf_hours':96},'noodle':{'short':'칼국수','words':['칼국수'],'price':{'B':6200},'shelf_hours':720}}
 u=[{'unit':'1','sku':'rice','grade':'A','expires_at':now+100000},{'unit':'2','sku':'rice','grade':'C','expires_at':now+90000},{'unit':'3','sku':'yog','grade':'B','expires_at':now+90000},{'unit':'4','sku':'old','name':'두유','grade':'C','expires_at':now+90000,'list_price':10000},{'unit':'5','sku':'noodle','grade':'B','expires_at':now+90000}]
 f={'now':now,'plan':p,'units':u};r=run({'fixture':f},kit);s=r['text'];assert s.startswith('마을곳간(jiseokkk): ');assert s.index('쌀')<s.index('요거트')<s.index('칼국수');assert '요거트 B 8,300(25h)' in s;assert '알뜰: 두유 C' in s[160:];assert r['front_length']<=160
 f['holds']={'3':{'until':now+20}};assert '요거트' not in run({'fixture':f},kit)['text']

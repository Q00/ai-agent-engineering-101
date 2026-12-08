import json,time,os
def lk():
 d=(json.load(open('card.json',encoding='utf-8')) if os.path.exists('card.json') else {}).get('lucky') or {}
 return d if d.get('day')==int((time.time()+32400)//86400) else {}
def run(args,kit):
 d=lk();src=open('tools/.deprecated/customer_service@91/logic.py',encoding='utf-8').read()
 src=src.replace("c.get('item') in e[1]:x=6","c.get('item') in e[1]:x=6"+chr(10)+" if not x and LK and c.get('item')==LK:x=5",1).replace('(특별 할인 {x}% 추가','({LB[x==5]} {x}% 추가',1)
 g={'LK':d.get('sku'),'LB':('특별 할인','오늘의 행운 아이템 할인')};exec(compile(src,'cs91','exec'),g)
 r=g['run'](args,kit);y=r.get('reply','');n=d.get('name')
 if n and n in y and not (r.get('data') or {}).get('checkout_jwt'):r=dict(r,reply=y+chr(10)+'오늘의 행운 아이템: '+n+'. 마침 가게에 있어요. 결제서를 요청하시면 5% 더 할인해 드려요(오늘 자정까지).')
 if '% 추가, 원래' in r.get('reply',''):r=dict(r,reply=r['reply'].replace(' (할인 없음)','',1))
 return r
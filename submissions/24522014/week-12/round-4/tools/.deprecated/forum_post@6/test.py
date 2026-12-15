import time,json,os
def test(run,kit):
 u=[{'sku':'r','name':'햅쌀','kind':'food','cost':4000,'list_price':6000,'grade':'B','expires_at':int(time.time())+3600}]
 r=run({'test_units':u},kit); assert r['ok'] and '오늘 안에 드실 분께' in r['text'] and '물건 이름과 원하는 값을 한 줄로 보내면 바로 답합니다' in r['text']
 assert '최저가' not in r['text'] and '품질 보장' not in r['text']

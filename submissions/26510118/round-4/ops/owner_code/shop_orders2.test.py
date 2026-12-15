import re,json,time
from pathlib import Path
def test(run,kit):
 assert run({},kit)['ok'] is False
 src=Path(__file__).with_name('logic.py').read_text(encoding='utf-8')
 U={'intent':'buy','item':'매트리스','sku':None,'budget':300000,'specs':['퀸'],'topics':[],'exclude':[]}
 ns={'re':re,'json':json,'time':time,'D':Path('data')}
 ns['understand']=lambda k,raw,h,r,p,t:dict(U)
 ns['_core']=lambda a,k:(ns['understand'](k,a['text'],{},{},{},0),{'reply':'지금 조건에 맞는 판매 가능 재고는 없습니다.'})[1]
 exec(compile(src,'<shop_orders>','exec'),ns)
 class T:testing=True
 y=ns['_core']({'text':'퀸 매트리스 2개 주세요','claimed_from':'시험-0000'},T())
 assert y=={'reply':'지금 조건에 맞는 판매 가능 재고는 없습니다.'}
 assert ns['_OS']['u']['item']=='매트리스'
 assert ns['_os_result'](y)[0]=='no_stock'
 assert ns['_os_result']({'defer':True})[0]=='deferred'
 assert ns['_os_result']({'reply':'세탁기: 시장 카탈로그에는 없어 어느 가게도 팔 수 없습니다.'})[0]=='not_in_market'
 assert ns['_os_result']({'reply':'노트북: 시장 카탈로그에는 그 본체가 없고 액세서리만 있어 어느 가게도 팔 수 없습니다.'})[0]=='not_in_market'
 assert ns['_os_result']({'reply':'상세 치수표는 시장 카탈로그에 없어 따로 드리지 못합니다.'})[0]=='other'
 assert re.findall(ns['NIM'],'안내\n휴대전화: 시장 카탈로그에는 없고\n세탁기: 그 품목은 시장 카탈로그에 없어')==['휴대전화','세탁기']
 assert ns['_os_result']({'reply':'G0667d440 지누스 퀸 313,065원','data':{'checkout_jwt':'h.e30.s'}})[0]=='checkout'
 assert ns['_os_result']({'reply':'지누스 퀸 / 현재 A등급 / 313,065원 / 72시간 보증 포함'})[0]=='offered'
 assert ns['_os_result']({'reply':'총 96,669원 전액 환불이 완료됐습니다.'})[0]=='other'
 assert ns['_os_qty']('퀸 매트리스 2개 주세요')==2 and ns['_os_qty']('냉장고 두 대')==2 and ns['_os_qty']('소파')is None

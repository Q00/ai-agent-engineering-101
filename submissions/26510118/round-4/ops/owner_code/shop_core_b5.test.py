from pathlib import Path
R={'words':['냉장고', '냉동고', '건조기', '세탁기', '청소기', '전자레인지', '전기밥솥', '밥솥', 'tv', '텔레비전', '모니터', '에어컨', '선풍기', '제습기', '가습기', '공기청정기', '난방기', '히터', '온풍기', '소파', '매트리스', '침대', '침구', '이불', '커튼', '러그', '수납장', '책상', '테이블', '식탁', '의자', '스피커', '카메라', '컴퓨터']}

def test(run,kit):
 g=run.__globals__;mine={k:g[k] for k in ('wanted_words','neg_spans','claim','rules181','greet_key','norm182','catalog_missing','bounds')}
 exec(compile(Path('tools/shop_core_a/logic.py').read_bytes(),'<shop_core_a>','exec'),g);old=g['bounds'];g.update(mine)
 ww=lambda s:g['wanted_words'](R,s)
 assert g['GREET'].startswith('다시 찾아') and g['returning']('') is False
 assert callable(g['decide']) and callable(g['_core']) and callable(g['select_item'])
 assert '건조기' not in ww('세탁기를 찾습니다. 건조기나 스타일러는 필요 없습니다.')
 assert not {'컴퓨터','냉장고'}&set(ww('휴대용 플레이어를 찾아요. 컴퓨터나 냉장고 같은 다른 가전은 필요 없습니다.'))
 assert ww('책상 재고가 확인되기 전에는 의자 등 다른 품목은 필요 없습니다.')==['책상']
 assert ww('모니터가 없으면 입고 일정만 알려주시고 다른 가전은 권하지 않으셔도 됩니다.')==['모니터']
 assert '매트리스' not in ww('저는 매트리스가 아니라 식탁과 의자 세트를 찾습니다')
 assert '매트리스' in ww('침대 매트리스가 아니라 토퍼 맞죠? 제가 찾는 건 퀸 침대용 매트리스예요')
 assert '냉장고' in ww('냉장고 찾는데, 김치냉장고는 필요 없어요')
 assert '건조기' not in ww('세탁기 없으면 건조기나 스타일러로 대신하진 않을게요.')
 import re
 assert re.sub(g['PCW'],'컴퓨터','게이밍 pc나 데스크탑 있나요, 조립 pc도 좋아요')=='게이밍 컴퓨터나 컴퓨터 있나요, 컴퓨터도 좋아요'
 r=g['rules181']({'categories':['가구/침구>','컴퓨터>'],'faq':{'delivery':['배송','x']}})
 assert r['categories']==['가구/침구>','컴퓨터/비디오게임>'] and list(r['faq'])[:2]==['delivery','pickup']
 c=g['claim']
 assert c('산 지 2시간 만에 매트리스가 고장 났습니다. 환불을 어떻게 처리해 주실 건지') and c('주문번호 o-a55d4a1d30f0 건 환불 상황')
 assert not c('집에서 쓰던 청소기가 고장 나서 새로 알아보는 중입니다') and not c('반품·교환 조건 알려주세요')
 assert not c('고장 난 냉장고 수거도 가능한지 알려주세요') and not c('침구가 고장 나서 이불이나 매트리스 보러 왔습니다')
 assert c('주문번호는 없지만 구매 후 4시간 만에 고장 났습니다')
 assert g['greet_key']('')=='' and g['greet_key']('a').startswith('greet:')
 T=1795920000;P={'fixed':{'fee_flat':210,'fee_pct':1,'refund_risk_pct':3,'holding_bp_per_hour':50,'retail_cap_pct':100,'first_markdown_pct_of_retail':90,'late_markdown_hours':40,'late_pct_of_retail':80},'adjustable':{'first_markdown_hours':24,'haggle_pct':80,'restock_targets':{'G9718023b':{'target':1,'expected_price':1949700},'G0667d440':{'target':3,'expected_price':313065}}}}
 U=lambda s,r,c,h:dict(sku=s,list_price=r,cost=c,supplied_at=T-h*3600)
 for h in (1,5,25,41):
  for u in (U('G0667d440',347850,219860,h),U('G4e4eabdb',649000,444177,h),U('G84e88e11',767250,438080,h),U('G59e3e5ff',195010,116654,h)):assert g['bounds'](u,P,T)==old(u,P,T),(u,h)
 assert g['bounds'](U('G9718023b',2699000,1681498,5),P,T)==(1949700,2429100)
 assert g['bounds'](U('G9c9f8f94',599000,429323,5),P,T)==(479200,539100)
 lo,hi=g['bounds'](U('G9718023b',2699000,1681498,30),P,T);assert lo==-(-100*(1+1681498+210)//96) and hi==2429100
 assert g['bounds'](U('G9718023b',2699000,1681498,30),P,T)[0]<old(U('G9718023b',2699000,1681498,30),P,T)[0]
 assert '건조기' not in ww('세탁기가 고장 났어요. 건조기나 스타일러 말고 세탁기만 찾습니다.') and '냉장고' in ww('냉장고 말고도 건조기도 보고 싶어요')
 assert c('아까 원래 결제 거래 해시까지 보내드렸습니다. 347,850원 환불이 처리됐는지 확인해 주세요') and not c('환불 조건이 어떻게 되나요')
 n=g['norm182']
 assert n(R,'본체 사양이랑 보증은 괜찮아 보이는데 가격 조정 되나요')=='컴퓨터 본체 사양이랑 보증은 괜찮아 보이는데 가격 조정 되나요'
 assert n(R,'태블릿을 찾아요. 본체만 원합니다')=='태블릿을 찾아요. 본체만 원합니다' and n(R,'본체 가격 알려 주세요')=='본체 가격 알려 주세요'
 assert not c('성남 아파트 배송 일정과 기존 매트리스 수거, 고장 나면 교환 어떻게 하나요')
 assert n(R,'세탁기 본체 재고 있나요')=='세탁기 본체 재고 있나요' and n(R,'청소기 본체만 주세요')=='청소기 본체만 주세요' and n(R,'50인치 텔레비전')=='50인치 tv'
 g['read']=lambda c,p,**k:[{'name':'갤럭시 노트북 파우치','list_price':15900},{'name':'다리미판','list_price':30000}]
 m=g['catalog_missing'](None,'노트북이나 다리미')
 assert m[0].startswith('노트북: 시장 카탈로그에는 그 본체가 없고') and m[1]=='다리미: 해당 품목은 현재 판매하지 않습니다.',m
 return True

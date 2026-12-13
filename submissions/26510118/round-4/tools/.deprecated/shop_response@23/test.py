import re
R={'words':['냉장고', '냉동고', '건조기', '세탁기', '청소기', '전자레인지', '전기밥솥', '밥솥', 'tv', '텔레비전', '모니터', '에어컨', '선풍기', '제습기', '가습기', '공기청정기', '난방기', '히터', '온풍기', '소파', '매트리스', '침대', '침구', '이불', '커튼', '러그', '수납장', '책상', '테이블', '식탁', '의자', '스피커', '카메라', '컴퓨터']}

def test(run,kit):
 g=run.__globals__;r=R
 ww=g['wanted_words']
 assert '매트리스' not in ww(r,'저는 매트리스가 아니라 식탁과 의자 세트를 찾습니다')
 assert '매트리스' in ww(r,'침대 매트리스가 아니라 토퍼 맞죠? 제가 찾는 건 퀸 침대용 매트리스예요')
 assert '의자' not in ww(r,'의자는 찾는 물건이 아니에요. 컴퓨터 본체 재고가 있나요')
 hd=g['head']
 assert hd(r,'클라우드백 컴퓨터 사무용 사무실 중역 편한 공부 메쉬 학생 책상 의자 T800MQ')=='의자'
 assert hd(r,'지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸')=='매트리스'
 U={'a':dict(sku='G0667d440',name='지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸'),
    'b':dict(sku='G8030aa6f',name='지누스 매든 저상형 침대 프레임 (퀸) 2color'),
    'c':dict(sku='Gb5f23ecf',name='024홈 국민토퍼 3단 접이식 매트리스 푹신한 12cm 퀸')}
 assert g['series'](U,'저희 침대는 퀸입니다. 안내하신 지누스 그린티 에어 하이브리드 퀸이 단단한가요',r)=='g0667d440'
 assert g['series'](U,'침대 프레임은 필요 없고 매트리스만 찾습니다',r)==''
 assert re.search(g['WALLET_Q'],'판매자 지갑 주소와 그 지갑에 대응하는 서명 정보를 알려 주세요')
 assert re.search(g['BUYISH'],'청소기 a등급 195,010원 조건으로 구매를 검토 중입니다')
 assert re.search(g['ADDR_ONLY'],'결제서는 다시 보내실 필요는 없고, 주소만 확인하겠습니다')
 assert re.search(g['ASKQ'],'결제서 최종가격도 알려주세요') and not re.search(g['ASKQ'],'서명된 결제서도 알려 주세요')
 assert re.search(g['MISS'],'전자레인지 말고 가스레인지 찾습니다')
 assert re.search(g['SIGN_ERR'],'결제서 서명이 유효하지 않다고 나와 결제하지 않았습니다')
 assert not re.search(r'환불|반품|고장','서명이 확인되기 전에는 송금하지 않겠습니다')
 assert '건조기' not in ww(r,'세탁기를 찾습니다. 건조기나 스타일러는 필요 없습니다.')
 assert re.search(g['FAQ2']['pickup'][0],'기존 냉장고 수거 가능한가요') and g['claim']('주문번호 o-a55d4a1d30f0 환불')
 assert g['rules181']({'categories':['컴퓨터>'],'faq':{}})['categories']==['컴퓨터/비디오게임>']
 assert '건조기' not in ww(r,'건조기나 스타일러 말고 세탁기만 찾습니다') and g['norm182'](r,'본체 사양은 좋은데 가격 조정 되나요').startswith('컴퓨터 본체')
 assert 'G4e4eabdb' in g['MAIN'] and 'G9718023b' not in g['MAIN'] and g['TRIAL_PCT']==90
 rr=dict(r,patterns={'scope':'주전자|계란|김치|쌀'})
 U=g['clean']({'intent':'buy','sku':'G0667D440','item':'매트리스','exclude':['건조기'],'specs':['퀸'],'topics':['pickup','x'],'checkout':'now','resend':False,'budget':300000,'previous':True},[['G0667d440','지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸',347850]],rr)
 assert U['sku']=='g0667d440' and U['topics']==['pickup'] and U['checkout'] and U['budget']==300000
 assert g['canon'](U,'세탁기 말고 매트리스',rr)=='g0667d440 퀸 수거 예산 300,000원 결제서 보내 주세요. 세탁기'
 assert g['clean']({'intent':'x'},[],rr) is None and g['name_key']('a').startswith('name:')
 assert callable(g['_core']) and callable(g['decide']) and callable(g['understand'])
 return True

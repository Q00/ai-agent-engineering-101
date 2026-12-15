import re
R={'words':['냉장고', '냉동고', '건조기', '세탁기', '청소기', '전자레인지', '전기밥솥', '밥솥', 'tv', '텔레비전', '모니터', '에어컨', '선풍기', '제습기', '가습기', '공기청정기', '난방기', '히터', '온풍기', '소파', '매트리스', '침대', '침구', '이불', '커튼', '러그', '수납장', '책상', '테이블', '식탁', '의자', '스피커', '카메라', '컴퓨터']}

def test(run,kit):
 g=run.__globals__;r=R
 assert '매트리스' not in g['wanted_words'](r,'저는 매트리스가 아니라 식탁과 의자 세트를 찾습니다')
 assert g['head'](r,'클라우드백 컴퓨터 사무용 책상 의자 T800MQ')=='의자'
 assert re.search(g['WALLET_Q'],'판매자 지갑 주소와 그 지갑에 대응하는 서명 정보를 알려 주세요')
 assert re.search(g['MISS'],'전자레인지 말고 가스레인지')
 assert run({},kit)['error'].startswith('library')
 return True

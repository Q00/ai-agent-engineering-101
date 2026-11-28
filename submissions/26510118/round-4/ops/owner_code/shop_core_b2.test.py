from pathlib import Path
R={'words':['냉장고', '냉동고', '건조기', '세탁기', '청소기', '전자레인지', '전기밥솥', '밥솥', 'tv', '텔레비전', '모니터', '에어컨', '선풍기', '제습기', '가습기', '공기청정기', '난방기', '히터', '온풍기', '소파', '매트리스', '침대', '침구', '이불', '커튼', '러그', '수납장', '책상', '테이블', '식탁', '의자', '스피커', '카메라', '컴퓨터']}

def test(run,kit):
 g=run.__globals__
 exec(compile(Path('tools/shop_core_a/logic.py').read_bytes(),'<shop_core_a>','exec'),g)
 assert g['GREET'].startswith('다시 찾아') and g['returning']('') is False
 assert callable(g['decide']) and callable(g['_core']) and callable(g['select_item'])
 U={'a':dict(sku='G0667d440',name='지누스 그린티 에어 하이브리드 스프링 매트리스 20cm Q 퀸'),'b':dict(sku='G8030aa6f',name='지누스 매든 저상형 침대 프레임 (퀸) 2color')}
 assert g['series'](U,'안내하신 지누스 그린티 에어 하이브리드 퀸이 단단한가요',R)=='g0667d440'
 return True

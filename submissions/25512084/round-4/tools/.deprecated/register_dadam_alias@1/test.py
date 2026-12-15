def test(run,kit):
 import re
 base='def run(args,kit):\n    return args\n'
 patch=run.__globals__['patch']; s=patch(base); assert patch(s)==s
 p='정보 조회만 합니다. 구매하지 않으며 결제서는 발급하지 말아 주세요. '
 ns={'re':re,'_SKU':re.compile(r'G[0-9a-f]{8}',re.I),'_clean':lambda t:t.removeprefix(p)}
 exec(s,ns); r=ns['run']
 for q in ('다담 양념 B등급 재고와 가격 알려 주세요.', '냉장 다담 된장/청국장/우렁강된장 양념 3개 골라담기 B등급 재고와 가격, 소비기한만 알려 주세요. 아직 구매하지 않습니다.','다담 양념 B등급 구매하겠습니다.'):
  a={'text':p+q,'context_id':'x'};out=r(a,kit); assert out['text'].startswith(p+'G65142db1') and out['context_id']=='x' and a['text']==p+q
 for q in ('다담 양념 5개 있나요','다담 양념, 계란 가격 알려 주세요','다담 쌈장 양념','다담 양념 G12345678','다담 양념 말고 된장','다담 된장 500g'):
  a={'text':q};assert r(a,kit) is a

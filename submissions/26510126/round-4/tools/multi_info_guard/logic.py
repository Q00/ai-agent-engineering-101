from pathlib import Path

def run(args,kit):
 p=Path('test_guard_sample.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:
  p.write_text("  # 정보 문의는 언급된 각 상품군을 빠짐없이 안내한다. 구매 요청은 기존 안전 경로로 처리한다.\n")
 s=p.read_text(); needle='  # 정보 문의는 언급된 각 상품군을 빠짐없이 안내한다. 구매 요청은 기존 안전 경로로 처리한다.\n'; assert s.count(needle)==1
 add="  if re.search(r'확인\s*(?:한|하고|후|뒤|해\s*본).*결정',original_t):\n   return {'reply':('확인 후 결정하실 수 있도록 재고를 안내합니다. 결제서는 선택하신 뒤 요청해 주세요.\\n'+'\\n'.join(info(u) for u in R[:8]) if R else '해당 조건에 맞는 재고를 확인하지 못했습니다. 선택하신 품목을 알려 주세요.')+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}\n"
 s=s.replace(needle,add+needle);compile(s,str(p),'exec') if not kit.testing else None;p.write_text(s);return {'ok':True}

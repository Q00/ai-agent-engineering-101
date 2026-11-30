from pathlib import Path

def patch(s):
 needle='  Q=re.findall('
 insert='''  # 정보 문의는 언급된 각 상품군을 빠짐없이 안내한다. 구매 요청은 기존 안전 경로로 처리한다.\n  if not re.search(r"구매|사겠|살게|살래|주문|결제|사고\\s*싶|보내\\s*주",original_t):\n   groups={"운동화":("운동화",),"치약":("치약",),"칫솔":("칫솔",),"셔틀콕":("셔틀콕",),"사탕":("사탕","캔디","민트"),"과자":("과자","스낵"),"미역":("미역",),"김":("김",)}\n   asked=[k for k in groups if k in original_t]\n   if len(asked)>=2:\n    lines=[]\n    for k in asked:\n     matches=[u for u in available if price(u) is not None and any(v in (u.get("name","")+" "+u.get("category","")) for v in groups[k])]\n     if matches:\n      seen=set(); listed=[]\n      for u in matches:\n       key=(u.get("sku"),u.get("grade"))\n       if key not in seen:seen.add(key);listed.append(info(u))\n      lines.append(k+" 재고 있음: "+" / ".join(listed))\n     else:lines.append(k+" 없음")\n    return {"reply":"\\n".join(lines)+"\\n보관·포장 상태는 확인하지 않았습니다.","state":"completed"}\n'''
 if s.count(needle)!=1:raise ValueError('삽입점 오류')
 return s.replace(needle,insert+needle)

def run(args,kit):
 p=Path('test_multi_info_sample.txt' if kit.testing else 'test_handler_choice_logic.py')
 s='def f():\n  Q=re.findall(\n' if kit.testing else Path('tools/customer_handler/logic.py').read_text()
 result=patch(s)
 if not kit.testing:compile(result,str(p),'exec')
 p.write_text(result)
 return {'ok':True,'file':str(p)}
from pathlib import Path

def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text(encoding='utf-8')
 needle=" if re.search(r'[AB]\\s*등급\\s*(?:만|이상|이어야|아니면)|(?:가격|원|개|수량|무게|크기|사이즈).{0,12}(?:이하|이상|미만|초과|까지|만|맞춰)',text,re.I):deny=True"
 assert needle in p
 # 가격 제한 이외 표현이 남으면 그대로 거절하며, 가격 숫자는 전체 텍스트로 따로 검증한다.
 repl=""" price_limits=re.findall(r'(?:가격\\s*)?([0-9,]+)\\s*(?:원|크레딧|credits)\\s*(이하|이상|미만|초과)',text,re.I)
 limitless=re.sub(r'(?:가격\\s*)?[0-9,]+\\s*(?:원|크레딧|credits)\\s*(?:이하|이상|미만|초과)','',text,flags=re.I)
 if price_limits:
  deny=re.search(r'결제서[^.!?]{0,30}(보류|금지|발급하지|보내지|불필요|필요\\s*없|알려주세요)|말고|제외|거부|대체|작은|작게|소량|이상|이하|미만|초과|일치|확인\\s*필수|\\d+\\s*[~～-]\\s*\\d+|신선|냉장|냉동|보관\\s*상태',limitless,re.I)
  if re.search(r'안\\s*(?:사|살|삽|원)|아니|않|못\\s*(?:사|살)',limitless) and not re.search(r'C\\s*등급|서명\\s*확인',limitless,re.I):deny=True
 if re.search(r'[AB]\\s*등급\\s*(?:만|이상|이어야|아니면)|(?:가격|원|개|수량|무게|크기|사이즈).{0,12}(?:이하|이상|미만|초과|까지|만|맞춰)',limitless,re.I):deny=True"""
 p=p.replace(needle,repl)
 needle2="    if approx and norm(approx.group(1)) not in norm(u.get('name','')):continue"
 p=p.replace(needle2,needle2+"\n    if any((op=='이하' and p>int(n.replace(',',''))) or (op=='미만' and p>=int(n.replace(',',''))) or (op=='이상' and p<int(n.replace(',',''))) or (op=='초과' and p<=int(n.replace(',',''))) for n,op in price_limits):continue")
 Path('test_handler_choice_logic.py').write_text(p,encoding='utf-8');Path('test_handler_choice_test.py').write_text(Path('tools/customer_handler/test.py').read_text(encoding='utf-8'),encoding='utf-8');return {'ok':True}

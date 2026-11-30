from pathlib import Path
import re

def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text(); t=Path('tools/customer_handler/test.py').read_text()
 old="  t=re.sub(r'서명 확인 전에는"
 add="""  # 이름의 핵심 단어가 명시되고 후보 SKU가 하나일 때만 선택한다.
  if not C and not Q:
   named=set()
   for u in R:
    n=u.get('name','')
    words=[w for w in re.findall(r'[가-힣]{2,}',n) if w not in I and len(w)>=2]
    if any(w in t for w in words):named.add(u.get('sku'))
   if len(named)==1:C=named
"""
 assert old in s;s=s.replace(old,add+old,1)
 s=s.replace("(?<!조건 )맞으면|괜찮으면|안팎|", "안팎|",1)
 Path('test_handler_choice_logic.py').write_text(s);Path('test_handler_choice_test.py').write_text(t)
 return {'ok':True,'change':'명시 핵심 단어 단일 SKU 및 조건 괜찮으면 허용, 다른 조건은 안전 보류'}

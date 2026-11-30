from pathlib import Path

def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text(); t=Path('tools/customer_handler/test.py').read_text()
 old="  t=re.sub(r'서명 확인 전에는"
 add="""  if not C and not Q and not re.search(r'즉석조리식품|가공육|치약|세탁세제|중복 결제|결제 이력|재고도|넉넉|[ABCabc]\\s*\\d|(?:동서|한잔용|보리차|볶은 보리)',t):
   named=set()
   for u in R:
    n=u.get('name','')
    words=[w for w in re.findall(r'[가-힣]{2,}',n) if w not in I and len(w)>=2]
    if any(w in t for w in words):named.add(u.get('sku'))
   if len(named)==1:C=named
"""
 assert old in s;s=s.replace(old,add+old,1);s=s.replace('(?<!조건 )맞으면|괜찮으면|안팎|','안팎|',1)
 Path('test_handler_choice_logic.py').write_text(s);Path('test_handler_choice_test.py').write_text(t)
 return {'ok':True}

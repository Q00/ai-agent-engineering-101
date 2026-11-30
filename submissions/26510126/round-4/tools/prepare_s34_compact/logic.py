from pathlib import Path

def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text()
 old="  buy=len(codes)==1 and '결제서' in text and re.search('부탁|보내|발급',text) and not re.search('이하|이상|미만|초과|제외|말고|빼고|않|아니|마세요|조건|괜찮|시간|등급만|사이즈|크기|맞으면|안 할|하지 않|구매하지',text)"
 new="""  quantities=re.findall(r'\\d+(?:\\.\\d+)?\\s*(?:kg|g|입|구|롤|팩)',text,re.I)
  ignored={'국내산','냉장','신선','상품','재고','가격','등급','가족','제품','실제','기한','국산'}
  terms=re.findall(r'[가-힣]{2,}',text)
  for u in rows:
   name=u.get('name',''); hits=[w for w in re.findall(r'[가-힣]{2,}',name) if w not in ignored and w in terms]
   if quantities and len(hits)>=2 and sum(map(len,hits))>=6 and any(re.sub(r'\\s','',q).lower() in re.sub(r'\\s','',name).lower() for q in quantities): codes.add(u.get('sku'))
  buy=len(codes)==1 and '결제서' in text and re.search('부탁|보내|발급',text) and not re.search('이하|이상|미만|초과|제외|말고|빼고|않|아니|마세요|등급만|사이즈|크기|안 할|하지 않|구매하지|짧|대체|냉동',text)"""
 assert s.count(old)==1
 s=s.replace(old,new)
 Path('test_handler_choice_logic.py').write_text(s)
 Path('test_handler_choice_test.py').write_text(Path('tools/customer_handler/test.py').read_text())
 return {'logic_length':len(s),'test_length':len(Path('tools/customer_handler/test.py').read_text())}

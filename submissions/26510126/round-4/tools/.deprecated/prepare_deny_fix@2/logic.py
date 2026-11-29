from pathlib import Path
import re
def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text()
 old="|작은|작게|소량|안팎|이상|이하|미만|초과|일치|확인\\s*필수|\\d+\\s*[~～-]\\s*\\d+|신선|냉장|냉동|보관\\s*상태"
 new="|작은|작게|미만|초과|확인\\s*필수|\\d+\\s*[~～-]\\s*\\d+|냉동|보관\\s*상태"
 assert old in p;p=p.replace(old,new)
 old2="if (len(hits)>=2 and sum(map(len,hits))>=6) or (len(hits)>=1 and same):requested.add(u.get('sku'))"
 new2="if (len(hits)>=2 and sum(map(len,hits))>=6) or (len(hits)>=1 and same) or any(len(t)>=2 and any(w==t or w in (t+'이나',t+'나',t+'을',t+'를',t+'은',t+'는',t+'도',t+'가',t+'이',t+'랑',t+'과',t+'와') for w in words) for t in re.findall(r'[가-힣]{2,}',u.get('name','')) if t not in stop):requested.add(u.get('sku'))"
 assert old2 in p;p=p.replace(old2,new2)
 Path('test_handler_choice_logic.py').write_text(p);Path('test_handler_choice_test.py').write_text(Path('tools/customer_handler/test.py').read_text());return {'ok':True}

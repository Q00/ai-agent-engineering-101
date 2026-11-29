from pathlib import Path

def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text(encoding='utf-8')
 needle=" named=[u for u in units if u.get('sku') in requested]"
 insert=""" if not requested:
  words=re.findall(r'[가-힣A-Za-z0-9]+',text)
  for u in units:
   category=str(u.get('category','')).split('>')[-1]
   tokens=[t for t in re.findall(r'[가-힣]{2,}',category) if len(t)>=2]
   if any(any(w==t or w in (t+'을',t+'를',t+'이',t+'가',t+'이나',t+'나',t+'도') for w in words) for t in tokens):requested.add(u.get('sku'))
"""
 assert needle in p;p=p.replace(needle,insert+needle)
 Path('test_handler_choice_logic.py').write_text(p,encoding='utf-8');Path('test_handler_choice_test.py').write_text(Path('tools/customer_handler/test.py').read_text(encoding='utf-8'),encoding='utf-8');return {'ok':True}

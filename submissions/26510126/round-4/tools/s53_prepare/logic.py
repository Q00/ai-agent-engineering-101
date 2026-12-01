from pathlib import Path
import ast

def patch(s):
 s=s.replace('if not re.search(r"치약|세탁세제",t) and re.search(r"결제서",t)', 'if re.search(r"결제서",t)',1)
 anchor="  clean=re.sub("
 insert='''  # Extract enumerated nouns from the customer's own text; stock matching uses inventory names.\n  prefix=re.split(r"찾습니다|찾고|찾아요",t,maxsplit=1)[0]\n  chunks=re.split(r"[,，·]|과\\s+|와\\s+",prefix)\n  asked=[]\n  if len(chunks)>1:\n   for chunk in chunks:\n    words=re.findall(r"[가-힣A-Za-z0-9]{2,}",chunk)\n    if words:\n     w=words[-1]\n     w=re.sub(r"(?:을|를|은|는)$","",w)\n     if len(w)>=2 and w not in asked:asked.append(w)\n  def multi_info():\n   lines=[]\n   for q in asked:\n    found=[u for u in units if q in (u.get('name','')+' '+u.get('category','')) and info(u)]\n    if found:\n     skus={u.get('sku') for u in found}; lines.append(q+' 재고 있음 '+str(len(found))+'개: '+' / '.join(dict.fromkeys(info(u) for u in found)))\n    else:lines.append(q+' 판매 가능 재고 없음')\n   return '\\n'.join(lines)\n'''
 s=s.replace(anchor,insert+anchor,1)
 s=s.replace("return {'reply':info(u)+(' · 정확한 소비기한 '","return {'reply':(multi_info()+'\\n' if asked else '')+info(u)+(' · 정확한 소비기한 '",1)
 start=s.index("  groups={"); end=s.index("  return {'reply':'조건을 확인해 주세요.",start)
 s=s[:start]+'''  if asked:\n   lines=[multi_info()]\n  else:\n   terms=re.findall(r'[가-힣A-Za-z0-9]{2,}',t); terms += (['계란','달걀'] if re.search(r'생계란|계란|달걀',t) else []); lines=[info(u) for u in units if any(w in u.get('name','') or w in u.get('category','') for w in terms)]; lines=[x for x in lines if x][:8]\n'''+s[end:]
 ast.parse(s);return s

def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text(); r=patch(s); p=Path('test_s53_sample.py' if kit.testing else 'test_handler_choice_logic.py');p.write_text(r);return {'ok':True,'bytes':len(r)}
from pathlib import Path
import re
def run(args,kit):
 p=Path('test_s51_guard_copy.py' if kit.testing else 'test_handler_choice_logic.py'); s=p.read_text()
 a=s.index('  apple='); b=s.index("   if len({u.get('sku')",a)
 s=s[:a]+'''  clean=re.sub(r"다른\\s*\\S+.*?바꾸(?:지|진)\\s*마\\S*|조건 맞으면|없으면 없다고|남은 시간", "", t)
  short=bool(re.search(r"짧",clean))
  clean=re.sub(r"짧\\S*", "", clean)
  if re.search(r"결제서",t) and re.search(r"보내|발급|부탁",t) and not re.search(r"말고|제외|안 사고|이나|않|아닌|아니|금지|마세요|말아|보내지|발급하지|없이|없으면|신선|fresh|시간|일\\s*(?:이상|이내)|유통기한\\s*\\d|소비기한\\s*\\d|\\d[\\d,]*\\s*(?:원|크레딧)|예산|최대|최소|미개봉|인증|무항생제|알레르기|이상|이하|미만|초과|조건|또는|거나|혹은|아니면|확인하고|확인 후|원\\s*(?:까지|정도)",clean):
   def named(u):
    name=u.get('name',''); words=re.findall(r'[가-힣A-Za-z0-9]+',name)
    return bool(name and (name in t or len(words)>=2 and all(w in t for w in words)))
   matches=[u for u in units if named(u) and (not short or isinstance(u.get('expires_at'),(int,float)) and u['expires_at']-now>=43200) and info(u)]
''' +s[b:]
 p.write_text(s);return {'length':len(s)}
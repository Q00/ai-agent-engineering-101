from pathlib import Path
import re
def run(args,kit):
 p=Path('test_o38_logic.py');s=p.read_text();old='  generic_match=[]\n';new='  generic_match=[]\n  unsafe=bool(re.search(r"증명서.{0,30}(?:일치|맞)|[ABC]\\s*등급.{0,15}(?:안\\s*삽|안\\s*살|제외|말고)|사이즈|치수|검증|소포장|\\d+\\s*[~～-]\\s*\\d+\\s*(?:개|구|모)|각각|품목별",t,re.I))\n';assert s.count(old)==1;s=s.replace(old,new);s=s.replace('  if re.search(r"결제서",t) and re.search(r"부탁|보내|발급",t) and not re.search(r"도', '  if not unsafe and re.search(r"결제서",t) and re.search(r"부탁|보내|발급",t) and not re.search(r"도',1);s=s.replace('  if re.search(r"결제서",t) and re.search(r"보내|발급|부탁",t) and not re.search(', '  if not unsafe and re.search(r"결제서",t) and re.search(r"보내|발급|부탁",t) and not re.search(',1);p.write_text(s);return {'length':len(s)}

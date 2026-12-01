from pathlib import Path
import re
def run(args,kit):
 p=Path('test_o38_logic.py');s=p.read_text(); old='  if re.search(r"결제서",t) and re.search(r"보내|발급|부탁",t) and not re.search('
 assert old in s
 guard='  if re.search(r"(?:증명서.*(?:일치|맞)|조건\\s*(?:괜찮|맞)|넉넉|\\d+\\s*[~～-]\\s*\\d+\\s*(?:개|구|모)|[ABC]\\s*등급.{0,12}(?:안 살|제외|말고)|(?:\\d+\\s*(?:개|구|모)).{0,10}(?:재고|부탁))",t,re.I): clean += " 예산"\n'
 s=s.replace(old,guard+old,1);p.write_text(s);return {'length':len(s)}

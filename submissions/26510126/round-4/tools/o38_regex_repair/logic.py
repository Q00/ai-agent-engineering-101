from pathlib import Path
import re
def run(args,kit):
 p=Path('test_o38_regex_copy.txt' if kit.testing else 'test_o38_logic.py')
 if kit.testing:p.write_text('  if re.search(r"(?:조건\\\\s*맞|\\\\d+)",t,re.I): clean += " 예산"\n'*2)
 s=p.read_text(); lines=s.splitlines(True); out=[]; seen=False
 for line in lines:
  if '증명서.*(?:일치|맞)' in line or kit.testing and '조건\\\\s*맞' in line:
   if seen:continue
   seen=True;line=line.replace('\\\\','\\')
  out.append(line)
 assert seen
 s=''.join(out);p.write_text(s);return {'length':len(s),'guard':next(x for x in out if 'clean += " 예산"' in x)}

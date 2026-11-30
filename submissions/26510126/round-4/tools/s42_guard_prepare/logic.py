from pathlib import Path

def run(args,kit):
 p=Path('test_s42_guard.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("  if alternative:grade=[alternative.group(1),alternative.group(2)]\n  buy=not bad and len(C)==1\n")
 s=p.read_text(); old='  if alternative:grade=[alternative.group(1),alternative.group(2)]'; new="  if alternative:\n   remainder=clean[:alternative.start()]+clean[alternative.end():]\n   if re.search(r'\\b[ABC]\\s*등급',remainder,re.I):grade=['INVALID']\n   else:grade=[alternative.group(1),alternative.group(2)]"
 assert old in s;s=s.replace(old,new,1)
 old='  buy=not bad and len(C)==1';new="  unresolved=re.sub(r'nothing short-dated','',clean,flags=re.I) if short else clean\n  bad=bad or re.search(r'\\b(?:not|no|without|except|exclude|avoid|never|unless|only)\\b',unresolved,re.I)\n  buy=not bad and len(C)==1"
 assert old in s;s=s.replace(old,new,1);p.write_text(s);return {'updated':True}

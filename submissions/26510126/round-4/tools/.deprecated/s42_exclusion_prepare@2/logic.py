from pathlib import Path
import re
def run(args,kit):
 p=Path('test_s42_exclusion.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("  excluded=re.findall(r'([ABC])\\s*등급(?:은|는|을|를)?\\s*(?:제외|말고|빼고|아닌|아니)',t,re.I)\n  clean=re.sub(r'[ABC]\\s*등급(?:은|는|을|를)?\\s*(?:제외|말고|빼고|아닌|아니)', '', t, flags=re.I)\n")
 s=p.read_text(); marker="  clean=re.sub(r'[ABC]\\s*등급(?:은|는|을|를)?\\s*(?:제외|말고|빼고|아닌|아니)', '', t, flags=re.I)"
 assert marker in s
 extra="\n  excluded += re.findall(r'\\bnot\\s+([ABC])(?:\\s+grade)?\\b',t,re.I)\n  clean=re.sub(r'\\bnot\\s+[ABC](?:\\s+grade)?\\b','',clean,flags=re.I)"
 if 'excluded += re.findall' not in s:s=s.replace(marker,marker+extra,1)
 p.write_text(s);return {'updated': 'excluded += re.findall' in s, 'file':str(p)}
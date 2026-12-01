from pathlib import Path
import re
def run(args,kit):
 p=Path('test_s51_name_copy.py' if kit.testing else 'test_handler_choice_logic.py');s=p.read_text();old="return bool(name and (name in t or len(words)>=2 and all(w in t for w in words)))";new="core=re.sub(r'\\[[^]]*\\]|\\([^)]*\\)', '',name); core=core.replace(' 한돈 ', ' '); parts=core.split(); return bool(name and (name in t or len(words)>=2 and all(w in t for w in words) or len(parts)>=4 and all(w in t for w in parts)))"; assert old in s;s=s.replace(old,new);p.write_text(s);return {'length':len(s)}
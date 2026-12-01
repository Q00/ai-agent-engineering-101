from pathlib import Path
def run(args,kit):
 p=Path('test_o38_guard_copy.py' if kit.testing else 'test_o38_logic.py')
 if kit.testing:p.write_text('def f(t):\n  unsafe=bool(re.search(r"X",t,re.I))\n')
 s=p.read_text();old='  unsafe=bool(re.search(r"';assert s.count(old)==1
 s=s.replace(old,'  unsafe=bool(re.search(r"(?:등급.{0,20}일치.{0,20}증명서|증명서.{0,30}(?:일치|맞)|안팎)|',1)
 compile(s,str(p),'exec');p.write_text(s);return {'length':len(s)}
from pathlib import Path
def run(args,kit):
 p=Path('test_o38_vague_copy.py' if kit.testing else 'test_o38_logic.py')
 a=r'증명서.*(?:일치|맞)|넉넉';b=r'증명서.*(?:일치|맞)|조건\s*괜찮|넉넉'
 if kit.testing:p.write_text(a)
 s=p.read_text();assert s.count(a)==1;s=s.replace(a,b);compile(s,str(p),'exec') if not kit.testing else None;p.write_text(s);return {'ok':True}

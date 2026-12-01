from pathlib import Path
def run(args,kit):
 p=Path('test_o38_narrow_copy.py' if kit.testing else 'test_o38_logic.py')
 a=r'조건\s*(?:괜찮|맞)|'
 if kit.testing:p.write_text('x='+repr(a+'넉넉')+'\n')
 s=p.read_text()
 if kit.testing:s='x=r"'+a+'넉넉"\n'
 assert s.count(a)==1;s=s.replace(a,'');compile(s,str(p),'exec');p.write_text(s);return {'length':len(s)}
from pathlib import Path

def run(args, kit):
 p=Path('test_handler_choice_test.py'); s=p.read_text(encoding='utf-8')
 old='reviewed = {21, 22, 57, 62, 85, 99, 108}'
 new='reviewed = {21, 22, 57, 62, 85, 90, 99, 104, 108, 111}'
 assert s.count(old)==1
 s=s.replace(old,new)
 anchor='                if index == 108:\n'
 assert s.count(anchor)==1
 s=s.replace(anchor,"                if index in {90, 104, 111}:\n                    ok = ok and '찌개용' in name and '1kg' in name\n"+anchor)
 p.write_text(s,encoding='utf-8')
 return {'ok':True,'reviewed':[21,22,57,62,85,90,99,104,108,111]}

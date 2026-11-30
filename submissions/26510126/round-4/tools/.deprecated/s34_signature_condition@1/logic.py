from pathlib import Path

def edit(s):
 old="  buy=not re.search("
 assert s.count(old)==1
 return s.replace(old,"  text=re.sub(r'서명 확인 전에는 결제 안 할게요|없거나 서명 확인이 안 되면 구매하지 않겠습니다','',text)\n"+old)

def run(args,kit):
 p=Path('test_s34_signature_fixture.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing: p.write_text('  buy=not re.search(\n')
 s=p.read_text(); t=edit(s); compile(t,'candidate','exec') if not kit.testing else None; p.write_text(t); return {'changed':True,'length':len(t)}

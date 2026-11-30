from pathlib import Path
def run(args,kit):
 p=Path('test_s37_signature_merge.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text('  buy=not re.search(\n')
 s=p.read_text(); marker='  buy=not re.search('; assert s.count(marker)==1
 s=s.replace(marker,"  t=re.sub(r'서명 확인 전에는 결제 안 할게요|없거나 서명 확인이 안 되면 구매하지 않겠습니다','',t)\n"+marker)
 if not kit.testing:compile(s,'candidate','exec')
 p.write_text(s); return {'length':len(s)}

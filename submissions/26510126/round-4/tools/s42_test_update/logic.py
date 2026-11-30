from pathlib import Path
def run(args,kit):
 p=Path('test_s42_test_update.txt' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('i in {21,22,57,62,85,90,99,103,104,108,111,114,120,121}\n R=[1]\n')
 s=p.read_text(); old='i in {21,22,57,62,85,90,99,103,104,108,111,114,120,121}'; assert old in s; s=s.replace(old,old[:-1]+',125}',1)
 if not kit.testing:
  marker=" assert len(R)>=117"; assert marker in s; s=s.replace(marker,marker+"; assert R[125]['text']=='생계란 아직 있습니까? 등급, 소비기한, 수량과 가격 확인해 주시고, 조건 괜찮으면 결제할 수 있게 서명된 결제서도 부탁하이소.'",1)
 p.write_text(s); return {'ok':True}

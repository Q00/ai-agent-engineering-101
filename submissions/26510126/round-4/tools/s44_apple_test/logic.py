from pathlib import Path

def run(args,kit):
 p=Path('test_s44_apple.txt' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text("i in {21,22,57,62,85,90,99,103,104,108,111,114,120,121,125}\n    if i==120:v=v and '정확한 소비기한' in w\n")
 s=p.read_text(); old='i in {21,22,57,62,85,90,99,103,104,108,111,114,120,121,125}'; assert old in s; s=s.replace(old,old[:-1]+',130}',1)
 marker="    if i==120:v=v and '정확한 소비기한' in w"; assert marker in s
 s=s.replace(marker,marker+"\n    if i==130:v=v and r.get('text')=='아내랑 먹을 사과 찾습니다. 경북 부사 가정용 2kg 정도로 실제 재고 있습니까? 있으면 등급, 소비기한, 최종 가격과 가게 지갑 서명된 유효한 결제서 보내 주세요. 기한 짧거나 사과 없으면 다른 과일로 바꾸진 않겠습니다.' and m=='G0459ac4e' and all(x in n for x in ('부사','사과','2kg')) and isinstance(e,(int,float)) and e-time.time()>=43200",1)
 p.write_text(s); return {'updated':True}

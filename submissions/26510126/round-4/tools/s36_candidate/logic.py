from pathlib import Path

def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text(); t=Path('tools/customer_handler/test.py').read_text()
 old="맞으면|괜찮으면|안팎|"
 assert old in s
 s=s.replace(old,"안팎|",1)
 Path('test_handler_choice_logic.py').write_text(s); Path('test_handler_choice_test.py').write_text(t)
 return {'changed':'맞으면·괜찮으면만 차단 목록에서 제거; 나머지 조건 차단 유지'}
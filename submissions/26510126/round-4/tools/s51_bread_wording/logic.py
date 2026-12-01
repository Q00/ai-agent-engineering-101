from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text(); old="'판매 가능 재고 없음'"; assert old in s;s=s.replace(old,"'판매 가능 재고가 확인되지 않았습니다'");p.write_text(s);return {'length':len(s)}

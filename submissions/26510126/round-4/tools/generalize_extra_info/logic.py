from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_extra_info_copy.txt' if kit.testing else 'test_handler_choice_logic.py');s=p.read_text();a="+' 결제서를 보내드립니다.'+' 보관·포장 상태는 확인하지 않았습니다.'";b="+' 결제서를 보내드립니다.'+''.join(' '+q+': '+(' / '.join(info(v) for v in units if q in v.get('name','') and info(v)) or '판매 가능 재고가 확인되지 않았습니다') for q in re.findall(r'([가-힣A-Za-z0-9]{2,})\\s*재고도',t))+' 보관·포장 상태는 확인하지 않았습니다.'";assert a in s;s=s.replace(a,b);ast.parse(s);p.write_text(s);return {'length':len(s)}
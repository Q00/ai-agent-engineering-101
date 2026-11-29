from pathlib import Path
def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text();old='|소량|안팎|이상|이하|미만|초과|일치|확인\\s*필수';new='|이상|이하|미만|초과|일치|확인\\s*필수';assert old in p;p=p.replace(old,new);Path('test_handler_choice_logic.py').write_text(p);Path('test_handler_choice_test.py').write_text(Path('tools/customer_handler/test.py').read_text());return {'ok':True}

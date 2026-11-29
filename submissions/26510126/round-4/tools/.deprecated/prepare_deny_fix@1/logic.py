from pathlib import Path
def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text();old="결제서.{0,30}(보류|금지|발급하지|보내지|불필요|필요\\s*없|알려주세요)";new="결제서[^.!?]{0,30}(보류|금지|발급하지|보내지|불필요|필요\\s*없|알려주세요)";assert p.count(old)==1;p=p.replace(old,new);Path('test_handler_choice_logic.py').write_text(p);Path('test_handler_choice_test.py').write_text(Path('tools/customer_handler/test.py').read_text());return {'ok':True}

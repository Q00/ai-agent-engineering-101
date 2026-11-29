from pathlib import Path

def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text(); old="bool(re.search(r'^(?:\\)|\\s)*(?:이나|나|또는|혹은)',text[codes[0].end():codes[1].start()]))"; new="bool(re.search(r'^(?:\\)|\\s)*(?:이나|나|또는|혹은)\\s*[^,;.!?]{0,100}$',text[codes[0].end():codes[1].start()]))" 
 if p.count(old)!=1: return {'ok':False,'reason':'pattern mismatch'}
 p=p.replace(old,new);Path('test_handler_choice_logic.py').write_text(p);Path('test_handler_choice_test.py').write_text(Path('tools/customer_handler/test.py').read_text());return {'ok':True,'old':old,'new':new}

from pathlib import Path

def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text()
 old="  bad=re.search(r'안팎|"
 new="  clean=re.sub(r'(?:다른\\s*(?:것|상품|제품|물건|과일|품목)(?:으로|로)?\\s*)?(?:바꾸진|바꾸지|바꾸지는|대체하지)\\s*않(?:겠|습|을|아|는|기)[가-힣]*', '', clean)\n  bad=re.search(r'안팎|"
 assert s.count(old)==1
 s=s.replace(old,new)
 compile(s,'candidate','exec')
 if not kit.testing:
  Path('test_handler_choice_logic.py').write_text(s)
  Path('test_handler_choice_test.py').write_text(Path('tools/customer_handler/test.py').read_text())
 return {'prepared':True}

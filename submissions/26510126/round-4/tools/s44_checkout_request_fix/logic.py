from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); old="buy=not bad and len(C)==1 and '결제서' in t and re.search('부탁|보내|발급',t)"; new="buy=not bad and len(C)==1 and '결제서' in t and (re.search('부탁|보내|발급',t) or re.search(r'서명\s*결제서(?:를|도)?\s*확인해\s*주',t))"
 if s.count(old)!=1:return {'ok':False,'matches':s.count(old)}
 if not kit.testing:p.write_text(s.replace(old,new))
 return {'ok':True,'matches':1}

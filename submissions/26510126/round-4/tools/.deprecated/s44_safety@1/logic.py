from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); needle="  bad=re.search(r'안팎|"; assert s.count(needle)==1
 s=s.replace(needle,"  if re.search(r'\\d+\\s*[~～-]\\s*\\d+\\s*(?:봉|미)|특대|조건\\s*(?:괜찮|맞)|등급이\\s*일치하는\\s*거래\\s*증명서', text): buy=False\n"+needle)
 compile(s,'candidate','exec')
 if not kit.testing:p.write_text(s)
 return {'ok':True}

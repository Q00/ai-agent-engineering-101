from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text(); line="  if re.search(r'\\d+\\s*[~～-]\\s*\\d+\\s*(?:봉|미)|특대|조건\\s*(?:괜찮|맞)|등급이\\s*일치하는\\s*거래\\s*증명서', text): buy=False\n"; assert line in s;s=s.replace(line,''); anchor="  buy=not bad and len(C)==1 and '결제서' in t and re.search('부탁|보내|발급',t)\n";assert anchor in s;s=s.replace(anchor,anchor+line.replace(', text)',', t)'));p.write_text(s);return {'ok':True}

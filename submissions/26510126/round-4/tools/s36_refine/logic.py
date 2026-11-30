from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); s=s.replace("r'안팎|\\d\\s*원", "r'괜찮으면|안팎|\\d\\s*원"); p.write_text(s)
 p=Path('test_handler_choice_test.py'); s=p.read_text().replace('{21,22,57,62,85,90,99,104,108,111,114}','{21,22,57,62,85,90,99,103,104,108,111,114}'); s=s.replace("if i==114:v=", "if i==103:v=v and all(x in n for x in ('찌개용','돼지고기','1kg'))\n    if i==114:v="); p.write_text(s)
 return {'ok':True}

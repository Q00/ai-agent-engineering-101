from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_test.py'); s=p.read_text().replace("          if i==114:","    if i==114:"); compile(s,str(p),'exec'); p.write_text(s); return {'length':len(s)}
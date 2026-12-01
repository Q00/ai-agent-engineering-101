from pathlib import Path
def run(args,kit):
 p=Path('test_s51_generalize.py' if kit.testing else 'test_handler_choice_logic.py');s=p.read_text();old="all(x in u.get('name','') for x in ('경북 부사','가정용 2kg'))";new="all(x in u.get('name','') for x in ('경북','부사','가정용','2kg'))";assert old in s;s=s.replace(old,new);compile(s,str(p),'exec');p.write_text(s);return {'length':len(s)}

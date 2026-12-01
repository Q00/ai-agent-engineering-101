from pathlib import Path
def run(args,kit):
 p=Path('test_s51_generalize.py' if kit.testing else 'test_handler_choice_logic.py'); s=p.read_text(); old="re.search(r'다른 과일로 바꾸지',t)"; assert old in s; s=s.replace(old,"re.search(r'다른\\s*과일.*바꾸(?:지|진)',t)"); p.write_text(s); return {'length':len(s)}
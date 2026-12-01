from pathlib import Path
def run(args,kit):
 s=Path('test_o38_logic.py').read_text();Path('test_handler_choice_logic.py').write_text(s);return {'length':len(s)}
from pathlib import Path
import ast
def run(args,kit):
 s=Path('test_o35_test_backup.txt').read_text();ast.parse(s);Path('test_handler_choice_test.py').write_text(s);return {'length':len(s)}
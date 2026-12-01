import ast
from pathlib import Path
def run(args,kit):
 p=Path('test_import_reduce.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('import base64\ndef f(x):\n return base64.urlsafe_b64encode(x),base64.urlsafe_b64decode(x)\n')
 s=p.read_text();old=s;s=s.replace('import base64','import base64')
 s=s.replace('base64.urlsafe_b64encode','base64.urlsafe_b64encode').replace('base64.urlsafe_b64decode','base64.urlsafe_b64decode')
 ast.parse(s);p.write_text(s);return {'before':len(old),'after':len(s)}

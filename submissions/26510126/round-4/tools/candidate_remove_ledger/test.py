import ast
from pathlib import Path
def test(run,kit):
 s=Path('test_handler_choice_logic.py').read_text(); assert "kit.market+'/api/ledger'" in s; ast.parse(s)

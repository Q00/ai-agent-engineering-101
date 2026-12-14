from pathlib import Path
_ns={}
exec(compile(Path('handler_v16_test.py').read_text(encoding='utf8'),'previous_test','exec'),_ns)
def test(run,kit):
 _ns['test'](run,kit)

import re, json, os, time
_src = open('state/a2a_new_v11.py', encoding='utf-8').read()
assert 'SIM = re.compile(' in _src and 'SIM.search(' in _src
_src = _src.replace('SIM = re.compile(', 'SIMRE = re.compile(').replace('SIM.search(', 'SIMRE.search(')
exec(compile(_src, 'a2a_new_v11', 'exec'), globals())
_r11 = run

def run(args, kit):
    return _r11(args, kit)

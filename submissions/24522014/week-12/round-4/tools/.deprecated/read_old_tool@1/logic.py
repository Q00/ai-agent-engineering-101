import os
import re

NAME_RE = re.compile(r'^[A-Za-z0-9_@]+$')

def run(args, kit):
    name = (args.get('name') or '').strip()
    if not name or not NAME_RE.match(name):
        return {'error': 'invalid name'}
    base = os.path.join('tools', '.deprecated', name)
    out = {}
    for fname in ('logic.py', 'test.py'):
        path = os.path.join(base, fname)
        if not os.path.isfile(path):
            return {'error': 'not found: ' + fname}
        with open(path, 'r', encoding='utf-8') as f:
            out[fname] = f.read()
    return out

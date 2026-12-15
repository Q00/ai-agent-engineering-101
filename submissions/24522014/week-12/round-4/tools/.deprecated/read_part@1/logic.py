import re

ALLOWED_FILES = {'logic.py', 'test.py', 'permission.yml'}
NAME_RE = re.compile(r'^[A-Za-z0-9_@]+$')

def slice_text(text, start, count):
    return text[start:start + count]

def run(args, kit):
    name = str(args.get('name', ''))
    file = str(args.get('file', ''))
    try:
        start = int(args.get('start', 0))
        count = int(args.get('count', 4500))
    except Exception:
        return {'error': 'bad start or count'}
    if not NAME_RE.match(name):
        return {'error': 'bad name'}
    if file not in ALLOWED_FILES:
        return {'error': 'bad file'}
    if start < 0 or count < 1:
        return {'error': 'bad range'}
    count = min(count, 4500)
    path = 'tools/' + name + '/' + file
    try:
        with open(path, 'r', encoding='utf-8') as f:
            text = f.read()
    except Exception as e:
        return {'error': 'read failed', 'detail': str(e)}
    return {'name': name, 'file': file, 'start': start, 'total': len(text), 'text': slice_text(text, start, count)}

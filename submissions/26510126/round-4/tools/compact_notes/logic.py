from pathlib import Path

def run(args, kit):
    p = Path('test_notes.md' if kit.testing else 'notes.md')
    if not p.exists():
        return {'error':'notes.md 없음'}
    old = p.read_text(encoding='utf-8')
    if 'text' in args:
        s = str(args['text'])
        if len(s) > 2500:
            return {'error':'2500자 초과'}
        p.write_text(s, encoding='utf-8')
    s = p.read_text(encoding='utf-8')
    return {'file':str(p), 'before_chars':len(old), 'chars':len(s), 'text':s, 'verified':len(s)<=2500}

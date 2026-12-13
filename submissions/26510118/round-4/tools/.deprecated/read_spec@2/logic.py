import re
from pathlib import Path


def section(text, chapter):
    marks = list(re.finditer(r'^## (\d+)\.[^\n]*', text, re.M))
    for i, mark in enumerate(marks):
        if int(mark.group(1)) == chapter:
            start = 0 if chapter == 0 else mark.start()
            end = marks[i+1].start() if i+1 < len(marks) else len(text)
            return text[start:end].rstrip()
    raise KeyError(chapter)


def run(args, kit):
    n = args.get('chapter')
    if type(n) is not int or not 0 <= n <= 10:
        return {'ok': False, 'error': 'chapter must be an integer from 0 to 10'}
    try:
        text = section(Path('spec.md').read_text(encoding='utf-8-sig'), n)
    except (OSError, UnicodeError, KeyError) as exc:
        return {'ok': False, 'error': type(exc).__name__}
    return {'ok': True, 'chapter': n, 'chars': len(text), 'text': text}

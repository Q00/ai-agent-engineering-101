import re, json, sys
t = open(sys.argv[1], encoding='utf-8-sig').read()
def section(text, ch):
    marks = list(re.finditer(r'^## (\d+)\.[^\n]*', text, re.M))
    for i, m in enumerate(marks):
        if int(m.group(1)) == ch:
            return text[0 if ch == 0 else m.start(): marks[i+1].start() if i+1 < len(marks) else len(text)].rstrip()
    raise KeyError(ch)
nums = [int(m.group(1)) for m in re.finditer(r'^## (\d+)\.', t, re.M)]
print('chapters', nums, 'total chars', len(t))
bad = 0
for n in nums:
    s = section(t, n)
    obs = json.dumps({'ok': True, 'chapter': n, 'chars': len(s), 'text': s}, ensure_ascii=False)
    flag = 'OVER' if len(s) > 5000 or len(obs) > 5900 else ''
    bad += bool(flag)
    print(f'{n:>2} chars {len(s):>5} obs {len(obs):>5} {flag}')
sys.exit(1 if bad else 0)

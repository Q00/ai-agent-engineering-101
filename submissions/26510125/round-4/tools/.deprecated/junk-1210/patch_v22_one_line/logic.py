import os

def run(args, kit):
    path = 'shop_agent/logic.py'
    try:
        with open(path, 'r', encoding='utf-8') as f:
            lines = f.read().splitlines(True)
        first = lines[:50]
        second = lines[50:93]
        if len(first) + len(second) != 93 or len(lines) != 93:
            return {'changed': False, 'reason': 'line_count', 'lines': len(lines)}
        text = ''.join(first + second)
        old = 'if med is None:return None'
        new = 'if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
        if 'cost*.5' in text:
            return {'changed': False, 'reason': 'already_patched', 'lines': 93}
        if text.count(old) != 1:
            return {'changed': False, 'reason': 'target_count', 'count': text.count(old), 'lines': 93}
        text = text.replace(old, new, 1)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        return {'changed': True, 'lines': len(text.splitlines()), 'replacement': True}
    except Exception as e:
        return {'changed': False, 'reason': type(e).__name__, 'error': str(e)}

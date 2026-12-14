import os

def run(args, kit):
    path = os.path.join(os.path.dirname(__file__), 'shop_agent', 'logic.py')
    if not os.path.exists(path):
        return {'changed': False, 'reason': 'missing'}
    with open(path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    if any('cost*.5' in x for x in lines):
        return {'changed': False, 'reason': 'already_patched', 'lines': len(lines)}
    if len(lines) != 93:
        return {'changed': False, 'reason': 'line_count', 'lines': len(lines)}
    old = 'if med is None:return None'
    new = 'if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    hits = [i for i, x in enumerate(lines) if old in x]
    if len(hits) != 1:
        return {'changed': False, 'reason': 'target_count', 'count': len(hits)}
    i = hits[0]
    lines[i] = lines[i].replace(old, new, 1)
    with open(path, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    return {'changed': True, 'lines': len(lines), 'line': i+1}

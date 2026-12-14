import os

def run(args, kit):
    path = os.path.join(os.getcwd(), 'shop_agent', 'logic.py')
    if not os.path.exists(path):
        return {'status':'missing'}
    with open(path, 'r', encoding='utf-8') as f:
        lines = f.read().splitlines(keepends=True)
    if any('cost*.5' in x for x in lines):
        return {'status':'already_patched','lines':len(lines)}
    first = lines[:50]
    second = lines[50:93]
    if len(first) != 50 or len(second) != 43 or len(lines) != 93:
        return {'status':'guard','lines':len(lines),'first':len(first),'second':len(second)}
    old = 'if med is None:return None'
    new = 'if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    hits = [i for i,x in enumerate(lines) if old in x]
    if len(hits) != 1:
        return {'status':'pattern_guard','hits':len(hits)}
    i = hits[0]
    lines[i] = lines[i].replace(old, new, 1)
    with open(path, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    return {'status':'patched','lines':len(lines),'line':i+1}

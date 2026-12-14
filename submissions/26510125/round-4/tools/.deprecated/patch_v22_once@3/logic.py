import os

def run(args, kit):
    path='shop_agent/logic.py'
    if not os.path.exists(path):
        return {'changed':False,'reason':'missing'}
    with open(path,encoding='utf-8') as f:
        lines=f.read().splitlines(True)
    first=lines[:50]
    second=lines[50:93]
    if len(first)+len(second)!=93 or len(lines)!=93:
        return {'changed':False,'reason':'line_count','lines':len(lines)}
    target='  if med is None:return None\n'
    replacement='  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))\n'
    if any('cost*.5' in x for x in lines):
        return {'changed':False,'reason':'already_changed'}
    if sum(1 for x in lines if x==target)!=1:
        return {'changed':False,'reason':'target_mismatch'}
    out=[replacement if x==target else x for x in lines]
    with open(path,'w',encoding='utf-8') as f:
        f.writelines(out)
    return {'changed':True,'lines':len(out)}

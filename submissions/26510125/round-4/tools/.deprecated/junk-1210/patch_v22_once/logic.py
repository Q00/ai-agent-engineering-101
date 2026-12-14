import os

def run(args, kit):
    path='shop_agent/logic.py'
    if not os.path.exists(path):
        return {'status':'not_found'}
    with open(path,'r',encoding='utf-8') as f:
        lines=f.read().splitlines(True)
    if any('cost*.5' in x for x in lines):
        return {'status':'already_patched','lines':len(lines)}
    if len(lines)!=93:
        return {'status':'wrong_line_count','lines':len(lines)}
    target='  if med is None:return None\n'
    hits=[i for i,x in enumerate(lines) if x==target or x.rstrip('\n')=='  if med is None:return None']
    if len(hits)!=1:
        return {'status':'target_mismatch','hits':len(hits)}
    i=hits[0]
    ending='\n' if lines[i].endswith('\n') else ''
    lines[i]='  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'+ending
    with open(path,'w',encoding='utf-8') as f:
        f.writelines(lines)
    return {'status':'patched','lines':len(lines)}

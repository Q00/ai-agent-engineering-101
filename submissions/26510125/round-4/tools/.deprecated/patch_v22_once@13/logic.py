import os

def run(args, kit):
    path='shop_agent/logic.py'
    if not os.path.exists(path):
        return {'status':'missing'}
    with open(path,encoding='utf-8') as f:
        lines=f.readlines()
    if any('cost*.5' in x for x in lines):
        return {'status':'already_done','lines':len(lines)}
    if len(lines)!=93:
        return {'status':'refuse','lines':len(lines)}
    old='  if med is None:return None\n'
    new='  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))\n'
    hits=sum(1 for x in lines if x==old)
    if hits!=1:
        return {'status':'refuse','reason':'target_count','count':hits,'lines':len(lines)}
    lines=[new if x==old else x for x in lines]
    with open(path,'w',encoding='utf-8') as f:
        f.writelines(lines)
    return {'status':'patched','lines':len(lines)}

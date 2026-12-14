import os

def run(args, kit):
    path='shop_agent/logic.py'
    with open(path, 'r', encoding='utf-8') as f:
        lines=f.readlines()
    if len(lines)!=93:
        return {'ok':False,'reason':'line_count','lines':len(lines)}
    old='  if med is None:return None\n'
    new='  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))\n'
    if old not in lines:
        if any('cost*.5' in x for x in lines):
            return {'ok':True,'already':True,'lines':93}
        return {'ok':False,'reason':'target_not_found','lines':93}
    if sum(1 for x in lines if x==old)!=1:
        return {'ok':False,'reason':'target_count','count':sum(1 for x in lines if x==old)}
    lines[lines.index(old)]=new
    with open(path,'w',encoding='utf-8') as f:
        f.writelines(lines)
    return {'ok':True,'lines':93,'replaced':True}

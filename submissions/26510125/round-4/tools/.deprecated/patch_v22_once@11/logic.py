import os

def run(args, kit):
    p='shop_agent/logic.py'
    with open(p,encoding='utf-8') as f:
        lines=f.read().splitlines(True)
    if len(lines)!=93:
        return {'ok':False,'reason':'line_count','lines':len(lines)}
    old='if med is None:return None'
    new='if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    hits=sum(old in x for x in lines)
    if hits!=1:
        return {'ok':False,'reason':'target_count','hits':hits}
    lines=[x.replace(old,new) if old in x else x for x in lines]
    with open(p,'w',encoding='utf-8') as f:f.writelines(lines)
    return {'ok':True,'lines':len(lines),'replaced':1}

import os

def run(args, kit):
    path='shop_agent/logic.py'
    with open(path, encoding='utf-8') as f:
        lines=f.read().splitlines(True)
    if len(lines)!=93:
        return {'status':'not_93','lines':len(lines)}
    old='if med is None:return None'
    new='if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    found=[i for i,x in enumerate(lines) if old in x]
    if len(found)!=1:
        return {'status':'target_not_unique','matches':len(found)}
    i=found[0]
    lines[i]=lines[i].replace(old,new,1)
    with open(path,'w',encoding='utf-8') as f:
        f.write(''.join(lines))
    return {'status':'patched','lines':93,'line':i+1}

import os

def run(args, kit):
    path='logic.py'
    with open(path,'r',encoding='utf-8') as f:
        lines=f.read().splitlines(True)
    if len(lines)!=93:
        return {'status':'refused','lines':len(lines)}
    old='if med is None:return None'
    new='if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    matches=sum(old in line for line in lines)
    if matches!=1:
        return {'status':'refused','matches':matches,'lines':len(lines)}
    out=[line.replace(old,new) if old in line else line for line in lines]
    with open(path,'w',encoding='utf-8') as f:
        f.write(''.join(out))
    return {'status':'patched','lines':len(out),'matches':matches}

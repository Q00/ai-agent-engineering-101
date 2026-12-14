from pathlib import Path

def run(args, kit):
    p=Path('shop_agent/logic.py')
    if not p.exists(): return {'status':'missing'}
    lines=p.read_text().splitlines(True)
    if len(lines)!=93: return {'status':'refused','lines':len(lines)}
    old='if med is None:return None'
    new='if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    n=sum(1 for x in lines if x.rstrip('\n')==old)
    if n==0:
        return {'status':'already_or_not_found','cost_half':any('cost*.5' in x for x in lines)}
    if n!=1: return {'status':'refused','matches':n}
    lines=[x.replace(old,new) for x in lines]
    p.write_text(''.join(lines))
    return {'status':'patched','lines':len(lines)}

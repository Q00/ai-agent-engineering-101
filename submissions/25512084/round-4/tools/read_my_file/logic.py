import os
def run(args,kit):
    p=str(args.get('path') or '')
    if not p or '..' in p.split('/'):
        return {'error':'bad path'}
    base=os.getcwd()
    full=os.path.join(base,p)
    if not os.path.isfile(full):
        return {'error':'not found','path':p,'cwd':base,'files':sorted(os.listdir(base))[:60]}
    off=int(args.get('offset') or 0)
    ln=int(args.get('length') or 4000)
    if off<0 or ln<1: return {'error':'bad offset/length'}
    ln=min(ln,8000)
    with open(full,'r',encoding='utf-8',errors='replace') as f:
        f.seek(off)
        s=f.read(ln)
    size=os.path.getsize(full)
    nxt=off+len(s)
    return {'content':s,'next_offset':nxt,'eof':nxt>=size,'size':size}

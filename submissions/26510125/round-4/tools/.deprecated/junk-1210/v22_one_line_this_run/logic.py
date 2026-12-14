import os

def run(args, kit):
    p='shop_agent/logic.py'
    try:
        with open(p,'r',encoding='utf-8') as f:
            lines=f.read().splitlines(keepends=True)
        if len(lines)!=93:
            return {'changed':False,'reason':'line_count','lines':len(lines)}
        old='  if med is None:return None\n'
        new='  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))\n'
        if lines.count(old)!=1:
            return {'changed':False,'reason':'target_mismatch','matches':lines.count(old)}
        lines[lines.index(old)]=new
        with open(p,'w',encoding='utf-8') as f:f.write(''.join(lines))
        return {'changed':True,'lines':93}
    except Exception as e:
        return {'changed':False,'reason':str(e)}

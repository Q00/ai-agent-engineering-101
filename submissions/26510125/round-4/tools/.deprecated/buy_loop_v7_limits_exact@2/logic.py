import os

def run(args, kit):
    path='buy_loop/logic.py'
    if not os.path.exists(path): return {'status':'not_found'}
    with open(path,'r',encoding='utf-8') as f: lines=f.read().splitlines(True)
    if len(lines)!=50: return {'status':'wrong_line_count','lines':len(lines)}
    old1='            spent=0\n'
    old2='            if time.time()-float(z.get(\'ts\',0))<=3600:spent+=int(z.get(\'total\',0))\n'
    old3='            if spent+int(total)>200000:\n'
    if lines.count(old1)!=1 or lines.count(old2)!=1 or lines.count(old3)!=1:
        return {'status':'pattern_mismatch','matches':[lines.count(old1),lines.count(old2),lines.count(old3)]}
    out=[]
    for line in lines:
        if line==old1: out.append('            spent=0;spent24=0\n')
        elif line==old2:
            out.append(line)
            out.append("            if time.time()-float(z.get('ts',0))<=86400:spent24+=int(z.get('total',0))\n")
        elif line==old3: out.append('            if spent+int(total)>150000 or spent24+int(total)>2000000:\n')
        else: out.append(line)
    if len(out)!=51: return {'status':'unexpected_result_lines','lines':len(out)}
    with open(path,'w',encoding='utf-8') as f: f.writelines(out)
    return {'status':'patched','lines':len(out)}

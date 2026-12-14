import os

def run(args, kit):
    path='buy_loop/logic.py'
    if not os.path.exists(path): return {'status':'not_found'}
    with open(path,'r',encoding='utf-8') as f: lines=f.read().splitlines(True)
    if len(lines)!=51: return {'status':'wrong_line_count','lines':len(lines)}
    old='    for _ in range(tries):\n'
    if lines.count(old)!=1: return {'status':'pattern_mismatch','matches':lines.count(old)}
    i=lines.index(old)
    lines[i]='    for i in range(tries):\n'
    lines.insert(i+1,'        if i>0:time.sleep(10)   # the market allows one quote per 10 s; the 2nd quote right after a purchase came back 429\n')
    if len(lines)!=52: return {'status':'unexpected_result_lines','lines':len(lines)}
    with open(path,'w',encoding='utf-8') as f: f.writelines(lines)
    return {'status':'patched','lines':len(lines)}

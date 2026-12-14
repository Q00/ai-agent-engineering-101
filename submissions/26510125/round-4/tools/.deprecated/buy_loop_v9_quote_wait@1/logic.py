def run(args, kit):
    path='buy_loop/logic.py'
    try:
        with open(path,'r',encoding='utf-8') as f:
            lines=f.read().splitlines(True)
        if len(lines)!=51:
            return {'status':'not_patched','reason':'line_count','lines':len(lines)}
        old='    for _ in range(tries):'
        new='    for i in range(tries):'
        if sum(old in x for x in lines)!=1:
            return {'status':'not_patched','reason':'loop_pattern'}
        idx=next(i for i,x in enumerate(lines) if old in x)
        if idx+1>=len(lines):
            return {'status':'not_patched','reason':'missing_body'}
        wait='        if i>0:time.sleep(10)   # the market allows one quote per 10 s; the 2nd quote right after a purchase came back 429\n'
        if 'if i>0:time.sleep(10)' in lines[idx+1]:
            return {'status':'not_patched','reason':'already_present'}
        lines[idx]=lines[idx].replace(old,new)
        lines.insert(idx+1,wait)
        if len(lines)!=52:
            return {'status':'not_patched','reason':'result_line_count','lines':len(lines)}
        with open(path,'w',encoding='utf-8') as f: f.writelines(lines)
        return {'status':'patched','lines':len(lines)}
    except Exception as e:
        return {'status':'not_patched','reason':str(e)}

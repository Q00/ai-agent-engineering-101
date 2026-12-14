def run(args, kit):
    lines=open('tools/replyform/logic.py',encoding='utf-8').readlines()
    start=max(1,int(args.get('start',1))); size=min(100,max(1,int(args.get('size',60))))
    return {'total':len(lines),'lines':''.join(f'{i}: {s}' for i,s in enumerate(lines,1) if start<=i<start+size)}

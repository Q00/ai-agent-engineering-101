def run(args,kit):
    s=int(args.get('start',0));e=int(args.get('end',3000))
    try:
        t=open('tools/customer_handler/logic.py',encoding='utf-8').read()
    except Exception:
        t=open('../customer_handler/logic.py',encoding='utf-8').read()
    return {'len':len(t),'text':t[s:e]}

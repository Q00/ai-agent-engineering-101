def test(run,kit):
 import ast
 s=open('data/merchant_v59.py',encoding='utf8').read()
 assert "q=str(args.get('text') or '');task=args.get('task_id');now=time.time()" in s
 r=run({},kit);assert r['ok'] and r['changed']

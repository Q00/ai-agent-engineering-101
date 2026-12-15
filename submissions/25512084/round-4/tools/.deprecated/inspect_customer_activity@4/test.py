import builtins,io,json,time

def test(run,kit):
 now=time.time(); rows=[{'timestamp':now-100,'task_id':'old','request':'old'}, {'time':now-5,'task':'new','SKU':'G12345678','price':5700,'outcome':'checkout_issued','request':'new'}, {'time':now-50,'task':'new','request':'older'}]; raw=''.join(json.dumps(x)+'\n' for x in rows); old=builtins.open
 def fake(path,*a,**kw): return io.StringIO(raw) if path=='logs/customer_activity.jsonl' else old(path,*a,**kw)
 builtins.open=fake
 try: r=run({'limit':1},kit)
 finally: builtins.open=old
 assert r['records'][0]['task_id']=='new' and r['records'][0]['offered_price']==5700 and r['unique_tasks']==2,r

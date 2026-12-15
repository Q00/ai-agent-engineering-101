import builtins,io,json,time

def test(run,kit):
    now=time.time(); rows=[{'timestamp':now-10,'task_id':'a','request':'최신'}, {'timestamp':now-100,'task_id':'b','request':'이전'}, {'timestamp':now-200,'task_id':'a','request':'오래된 중복'}, {'timestamp':now,'task_id':None}]; raw=''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows); old=builtins.open
    def fake(path,*a,**kw): return io.StringIO(raw) if path=='logs/customer_activity.jsonl' else old(path,*a,**kw)
    builtins.open=fake
    try: result=run({'limit':1},kit)
    finally: builtins.open=old
    assert result['count']==1 and result['records'][0]['task_id']=='a' and result['records'][0]['request']=='최신',result
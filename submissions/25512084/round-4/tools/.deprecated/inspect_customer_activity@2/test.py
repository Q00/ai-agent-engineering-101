import builtins, io, json, time

def test(run, kit):
    now=time.time()
    rows=[{'timestamp':now-20,'task_id':None,'request':'내부 호출','outcome':'offered'},{'timestamp':now-100,'task_id':'t1','request':'고객 요청 A','outcome':'offered'},{'timestamp':now-50,'task_id':'t1','request':'고객 요청 A 최신','outcome':'completed'},{'timestamp':now-4000,'task_id':'t2','request':'오래된 요청','outcome':'input_required'}]
    raw=''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows); oldopen=builtins.open
    def fakeopen(path,*a,**kw):
        if path=='logs/customer_activity.jsonl': return io.StringIO(raw)
        return oldopen(path,*a,**kw)
    builtins.open=fakeopen
    try: result=run({'limit':10},kit)
    finally: builtins.open=oldopen
    assert result['count']==2, result
    assert [r['task_id'] for r in result['records']]==['t1','t2'], result
    assert result['records'][0]['request']=='고객 요청 A 최신', result
    assert all(r.get('request')!='내부 호출' for r in result['records']), result
    assert result['records'][0]['age_seconds']>=0 and result['records'][1]['age_seconds']>=3990, result

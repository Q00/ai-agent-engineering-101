import builtins,io,json

def test(run,kit):
 old=builtins.open
 builtins.open=lambda *a,**k:io.StringIO(json.dumps({'text':'두부 있나요','reply':'있어요'},ensure_ascii=False)+'\n')
 try:r=run({},kit)
 finally:builtins.open=old
 assert r['total']==1 and r['records'][0]['reply']=='있어요'

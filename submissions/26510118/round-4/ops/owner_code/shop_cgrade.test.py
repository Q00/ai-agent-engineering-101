def test(run,kit):
 g=run.__globals__;cb,cc=g['c_bounds'],g['c_core']
 u=dict(sku='G84e88e11',list_price=767250,cost=498405,grade='C')
 g['_prev_bounds3']=lambda u,p,t:(519392,613800)
 assert cb(u,None,0)==(306900,383625) and cb(dict(u,grade='B'),None,0)==(519392,613800) and cb(dict(u,grade='A'),None,0)==(519392,613800)
 assert cb(dict(u,list_price=299000),None,0)==(119600,149500)
 g['_prev_bounds3']=lambda u,p,t:None
 assert cb(u,None,0) is None
 g['_prev_core2']=lambda a,k:a
 r=cc(dict(reply='삼성 건조기 / 현재 C등급 / 383,625원 / 72시간 보증 포함',state='input_required'),None)
 assert r['reply'].endswith('\n'+g['CNOTE']) and r['state']=='input_required'
 assert cc(dict(r),None)['reply'].count(g['CNOTE'])==1
 assert cc(dict(reply='현재 A등급'),None)=={'reply':'현재 A등급'} and cc('x',None)=='x'
 assert run({},kit)['ok'] is False
 return True

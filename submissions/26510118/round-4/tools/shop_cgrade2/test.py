def test(run,kit):
 g=run.__globals__;cb,cc=g['c_bounds'],g['c_core'];F=g['C_FROM']
 g['_prev_bounds3']=lambda u,p,t:(519392,613800)
 u=dict(sku='G84e88e11',list_price=767250,cost=498405,grade='C',supplied_at=F-200*3600)
 assert cb(u,None,F+3600)==(306900,383625) and cb(u,None,F+86399)==(306900,383625) and cb(u,None,F+86400)==(191813,230175)
 n=dict(u,supplied_at=F+86400)
 assert cb(n,None,F+86400+119*3600)==(306900,383625) and cb(n,None,F+86400+120*3600)==(191813,230175)
 assert cb(dict(u,grade='B'),None,F+86400)==(519392,613800) and cb(dict(u,grade='A'),None,F+86400)==(519392,613800)
 g['_prev_bounds3']=lambda u,p,t:None
 assert cb(u,None,F) is None
 g['_prev_core2']=lambda a,k:a
 r=cc(dict(reply='삼성 건조기 / 현재 C등급 / 230,175원 / 72시간 보증 포함',state='input_required'),None)
 assert r['reply'].endswith('\n'+g['CNOTE']) and r['state']=='input_required' and cc(dict(r),None)['reply'].count(g['CNOTE'])==1
 assert cc(dict(reply='현재 A등급'),None)=={'reply':'현재 A등급'} and cc('x',None)=='x'
 assert run({},kit)['ok'] is False
 return True

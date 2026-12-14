from logic import plan_scope

def test(run,kit):
    policy={'live_candidates':lambda kit,now:{'allow'},'scope':lambda facts,allow:{**facts,'rank_delta':0,'allowed':sorted(allow)}}
    args={'now':10,'facts':{'rank_delta':-2,'inventory':[{'sku':'allow'}]}}
    assert plan_scope("state",args["now"],args["facts"],policy)['allowed']==['allow']
    assert plan_scope("state",args["now"],args["facts"],policy)['rank_delta']==0

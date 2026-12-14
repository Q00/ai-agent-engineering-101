from pathlib import Path
from types import SimpleNamespace
from logic import (add, bounded_plan, bridge, restock_tool, collect, focus, index, native_check, projected_plan, qty_map, reconcile,
                   sample, stock_summary, summarize, wake_schedule)
import logic

def wake_and_check(kit):
    fn=wake_schedule
    def unexpected():raise AssertionError('unexpected refresh')
    assert fn({'open':False,'opens_at':200},lambda:100,unexpected)[:2]==(105,205)
    assert fn({'open':True,'closes_at':180},lambda:100,unexpected)[:2]==(83,183)
    assert fn({'open':False,'opens_at':124},lambda:100,unexpected)[:2]==(30,130)
    assert fn({'open':True,'closes_at':99},lambda:100,lambda:{'open':False,'opens_at':300})[:2]==(205,305)
    assert fn({'open':True,'closes_at':180,'next_opens_at':300},lambda:100,unexpected)[:2]==(205,305)
    root=Path('state');root.mkdir(exist_ok=True);old=logic.events;logic.events=lambda root:[]
    calls=[]
    def restock(args,kit):
        calls.append(args['op']);return {'window_closed':False,'bought':1}
    tools={'trade_book':{'run':lambda *a:{'ok':True}},'market_snapshot':{'snapshot':lambda *a:{'close_at':999}},'market_prices':{'pricing':lambda *a:{}},'restock':{'run':restock},'market_governance':{'governance':lambda *a:{}}}
    try:
        out=native_check({'plan_only':True},root,100,lambda path:{'open':True,'closes_at':180},tools.__getitem__,SimpleNamespace(name='test',shop_url=''),lambda:100)
        assert calls==['plan'] and out['buy_summary']['reason']=='plan_only' and out['next_wake_at']==183 and '실제 구매: 미시도' in out['wake_summary']
    finally:logic.events=old

def bridge_case(kit):
    root=Path('state'); seen=[]
    change={'changed':True,'before':{'bps':100,'flat':210},'after':{'bps':750,'flat':500},'source':'/api/chain'}
    def get(path):
        assert path=='/api/chain'; seen.append('chain'); return {'verified':True}
    def native(args,root,now,get,tools,kit,clock):
        tools('market_snapshot')['snapshot'](); tools('restock')['run']({'op':'plan'},kit)
        return tools('market_governance')['run']({'facts':{'ledger_synced':True}},kit)
    def gov(a,k):
        seen.append('gov'); return {'owner_proposals':['old'],'owner_alerts':['existing'],'rule_replan':['keep']}
    def fees(r,n,chain):
        assert r==root and n==10 and chain['verified'] and seen==['snapshot','plan','gov','chain']; return change
    def dump(r,n,f):
        assert f['owner_proposals']==['old'] and f['rule_replan']==['keep']; return ['new']
    def cycle(r,n,f,u):
        assert f['ledger_synced']; return {'disable_candidates':['x'],'lexicon_disable':u()}
    modules={'market_snapshot':{'snapshot':lambda:seen.append('snapshot')},'restock':{'run':lambda a,k:seen.append(a['op'])},'market_governance':{'run':gov},'market_policy_r10':{'fees':fees,'dumping':dump},'market_lexicon_cycle':{'cycle':cycle},'lexicon_update':{'update':lambda:True}}
    def call(args):
        seen.clear(); return bridge(native,args,root,10,get,modules.__getitem__,kit,lambda:10)
    result=call({}); alerts=result.pop('owner_alerts')
    assert alerts[0]=='existing' and alerts[1].startswith('[주인 알림]') and all(x in alerts[1] for x in ('100','210','750','500','/api/chain'))
    assert result=={'owner_proposals':['old','new'],'rule_replan':['keep'],'fee_status':change,'disable_candidates':['x'],'lexicon_disable':True}
    assert call({'plan_only':True})=={'owner_proposals':['old'],'owner_alerts':['existing'],'rule_replan':['keep']} and 'chain' not in seen

def test(run,kit):
    wake_and_check(kit); bridge_case(kit)
    def gone(name):raise FileNotFoundError(name)
    try:restock_tool(gone)
    except KeyError as error:assert error.args==('sku',)
    else:raise AssertionError('retired restock must fail the way it did before')
    assert restock_tool({'restock':{'run':1}}.__getitem__)=={'run':1}
    def get(path):
        if path=='/api/restock':return {'open':False,'opens_at':200,'closes_at':380}
        assert path=='/api/inventory'
        return {'units':[]}
    result=projected_plan(Path('state/_test/nonexistent'),get)
    assert result['window_closed'] and result['opens_at']==200 and result['miss_plan']==[] and result['sales_plan']==[]
    rows=[{'sku':'a','kind':'food','cost':8},{'sku':'a','kind':'food','cost':10},{'sku':'b','kind':'goods','cost':20}]
    out=summarize(rows,[{'sku':'a','sales_per_hour':2}])
    assert out['sellable_units']==3 and out['food_units']==2 and out['inventory'][0]=={'sku':'a','qty':2,'min_cost':8,'sales_per_hour':2}
    assert focus({'op':'stock_focus'}) and focus({'op':'inventory','skus':['Gab7c8b3d']}) and not focus({'op':'sellable_stock'}) and not focus({'plan_only':True})
    t=100_000; code='Gab7c8b3d'
    sample_rows=[[t-45000,4000],[t-21000,5000],[t-1500,6000]]
    z=sample(sample_rows,t)
    assert (z['window_hours'],z['samples'],z['median_credits'])==(24,3,5000)
    ledger=[{'seq':1,'ts':t-2200,'round':4,'kind':'settle','data':{'sku':code,'grade':'A','amount':9000,'shop':'ours'}},
            {'seq':2,'ts':t-1000,'round':4,'kind':'settle','data':{'sku':code,'grade':'A','amount':8900,'shop':'other'}}]
    state,cursor,aliases=add(ledger,[],0,[],'ours','',t)
    assert cursor==2 and len(state)==2 and add(ledger,state,cursor,aliases,'ours','',t+1)[0]==state
    vals,cats,pairs=index(state,set(aliases),{code:'식품>계란'},t)
    assert vals[code]['A']['samples']==2 and cats['식품>계란']['A']['median_credits']==8950 and pairs[code+':A']==[[t-1000,8900]]
    key='0x'+'a'*64
    tx,gas=collect([dict(kind='supply',ts=100,data=dict(shop='our',sku='G00000001',qty=2,tx_hash=key,units=['u1','u2']))],{},'our')
    assert len(tx)==1 and gas['u1']['credits']==103
    assert reconcile([1,1],tx,[],[{'tx_hash':key}])['미확정_건수']==0 and reconcile([1,2],tx,[],[{'tx_hash':None}])['미확정_건수']==1
    q=qty_map([{'sku':'G00000001','expires_at':None}],['G00000001'],50)
    assert bounded_plan({'opens_at':60},q,[{'sku':'G00000001','qty':3}])['owner_needs']['G00000001']==2
    x=stock_summary({'미확정_건수':0,'units':4,'sku_count':2,'sellable_units':None})
    assert x['sellable_units']==4 and x['sellable_skus']==2 and next(iter(x))=='미확정_건수'

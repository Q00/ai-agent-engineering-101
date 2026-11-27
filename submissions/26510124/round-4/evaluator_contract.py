"""Independent offline checks for the model-authored one-unit demand pilot evaluator."""
import ast,json,os,subprocess,sys,tempfile,time
from copy import deepcopy
from pathlib import Path


def cases(logic):
    tree=ast.parse(logic)
    for node in ast.walk(tree):
        if isinstance(node,ast.Import) and any(n.name not in ('json','time','math') for n in node.names):raise ValueError('Pure evaluator imports only')
        if isinstance(node,ast.ImportFrom) and (node.module!='pathlib' or any(n.name!='Path' for n in node.names)):raise ValueError('No external capabilities')
        if isinstance(node,ast.Name) and node.id in ('eval','exec','__import__','open','compile'):raise ValueError('No dynamic capabilities')
    now=time.time()
    e={'observed_at':now,'catalog':{},'fees':{'seller_bps':100,'seller_fixed':10},
       'rules':{'storage_per_day_bps':100},'money':{'gas_reserve_wei':100,'credit_wei':1}}
    raw={'observed_at':now,'ledger_observed_at':now,'raw':{'ledger':[], 'catalog':[{'sku':'x','kind':'goods','list_price':25000}]}}
    q={'status':'quoted','sku':'x','qty':1,'observed_at':now,'response':{'quote':'q1','expires_in':120,
       'total':10000,'goods':10000,'storage':0,'forum_fees':0,'units':[{'sku':'x','cost':10000,'kind':'goods','grade':'B'}]}}
    target={'sku':'x','qty':1,'min_grade':'B','max_total_credits':15000,'direct_request_count':2,
            'pricing':{'expected_sale_price':20000,'basis':'synthetic repeat demand'}}
    checks=[]
    for case in ('pilot','single_request','over_cap','null_grade','below_grade','expired','cheap_sale','public_sale'):
        a,b,c,t=deepcopy(e),deepcopy(raw),deepcopy(q),deepcopy(target)
        if case=='single_request':t['direct_request_count']=1
        if case=='over_cap':t['max_total_credits']=9999
        if case=='null_grade':c['response']['units'][0]['grade']=None
        if case=='below_grade':t['min_grade']='A'
        if case=='expired':c['observed_at']-=121
        if case in ('cheap_sale','public_sale'):b['raw']['ledger']=[{'seq':1,'kind':'settle','data':{'sku':'x','grade':'B','amount':10500 if case=='cheap_sale' else 15000}}]
        with tempfile.TemporaryDirectory() as tmp:
            prev=os.getcwd();os.chdir(tmp)
            try:
                d=Path('state/shop');d.mkdir(parents=True)
                for n,v in [('evidence.json',a),('evidence_raw.json',b),('supply_quote.json',c)]: (d/n).write_text(json.dumps(v))
                ns={};exec(compile(logic,'model_evaluator.py','exec'),ns)
                out=ns['run']({'_shop_policy':{'analyst_plan':{'id':'p1','targets':[t]}}},None)
                good=case in ('pilot','public_sale')
                assert out.get('status')==('evaluated' if good else 'rejected'),(case,out)
                saved=json.loads((d/'evidence.json').read_text())
                if good:
                    basis=saved['catalog']['x']['estimate_basis']
                    assert basis['source']==('repeated_direct_demand' if case=='pilot' else 'public_sale')
                    assert basis['reference_price']==(20000 if case=='pilot' else 15000)
                    if case=='pilot':assert basis['sale_seq'] is None and basis['confirmed_sale'] is False
                else:assert saved==a,'Rejected candidate cannot create an evaluation'
                checks.append({'case':case,'passed':True})
            finally:os.chdir(prev)
    return checks


def verify(args):
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'proposal.json';p.write_text(json.dumps(args))
        proc=subprocess.run([sys.executable,'-I',str(Path(__file__).resolve()),str(p)],capture_output=True,text=True,timeout=20)
        try:return json.loads(proc.stdout)
        except ValueError:return {'passed':False,'error':'independent_evaluator_contract_failed'}

if __name__=='__main__':
    try:print(json.dumps({'passed':True,'cases':cases(json.loads(Path(sys.argv[1]).read_text())['logic'])}))
    except Exception as e:print(json.dumps({'passed':False,'error':type(e).__name__}))

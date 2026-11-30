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
    for case in ('pilot','single_request','over_cap','null_grade','below_grade','expired','cheap_sale','public_sale',
                 'turnover','turnover_loss','turnover_bad_gas','turnover_bad_fee','legacy_slim'):
        a,b,c,t=deepcopy(e),deepcopy(raw),deepcopy(q),deepcopy(target)
        profile=None
        if case.startswith('turnover') or case=='legacy_slim':
            t['pricing']['expected_sale_price']=11200
            if case!='legacy_slim':profile={'profile':'turnover-v1','gas_credits':20,'seller_bps':100,'seller_fixed':10,'storage_bps':100}
        if case=='turnover_loss':t['pricing']['expected_sale_price']=10000
        if case=='turnover_bad_gas':profile['gas_credits']=101
        if case=='turnover_bad_fee':profile['seller_fixed']=0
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
                policy={'analyst_plan':{'id':'p1','targets':[t]}}
                if profile:policy['execution_pricing']=profile
                out=ns['run']({'_shop_policy':policy},None)
                good=case in ('pilot','public_sale','turnover')
                assert out.get('status')==('evaluated' if good else 'rejected'),(case,out)
                saved=json.loads((d/'evidence.json').read_text())
                if good:
                    basis=saved['catalog']['x']['estimate_basis']
                    assert basis['source']==('public_sale' if case=='public_sale' else 'repeated_direct_demand')
                    assert basis['reference_price']==(11200 if case=='turnover' else 20000 if case=='pilot' else 15000)
                    if case=='pilot':assert basis['sale_seq'] is None and basis['confirmed_sale'] is False
                    if case=='turnover':
                        assert basis['pricing_profile']=='turnover-v1' and basis['risk_5_percent']==0
                        assert basis['gas_reserve_credits']==20 and saved['money']==a['money']
                else:assert saved==a,'Rejected candidate cannot create an evaluation'
                checks.append({'case':case,'passed':True})
            finally:os.chdir(prev)
    return checks+recent_cases(logic)+food_clock_cases(logic)+empty_stock_cases(logic)


def recent_cases(logic):
    """Contract written independently of the model's proposed test code."""
    now=time.time();checks=[]
    for case in ('median','even','sparse','one_shop','latest_five','duplicate','conflict',
                 'fallback','no_demand','clock_missing','wrong_clock','future','ceiling','analyst_ceiling','unknown_reference','loss'):
        def sale(seq,price,age,shop='s1',grade='B'):
            return {'kind':'settle','seq':seq,'ts':100000-age,
                    'data':{'sku':'x','grade':grade,'amount':price,'shop':shop}}
        ledger=[sale(1,1000,180000),sale(2,14000,50),sale(3,15000,40,'s2'),sale(4,16000,30)]
        expected=15000;seqs=[4,3,2];source='recent_public_sales'
        if case=='even':ledger.append(sale(5,17000,20,'s2'));seqs=[5,4,3,2]
        if case=='sparse':ledger=ledger[:3];expected=14000;seqs=[3,2]
        if case=='one_shop':ledger[2]['data']['shop']='s1';expected=14000
        if case=='latest_five':
            ledger.extend([sale(5,17000,20),sale(6,18000,10),sale(7,19000,5,'s2')]);expected=17000;seqs=[7,6,5,4,3]
        if case=='duplicate':ledger.extend([deepcopy(ledger[-1])]*6)
        if case=='conflict':ledger.append(sale(4,19999,30))
        if case=='future':ledger.extend([sale(8,1000,-1),sale(9,1000,1,grade='C')])
        if case in ('fallback','no_demand'):ledger=ledger[:1];expected=20000;seqs=[];source='repeated_direct_demand'
        if case in ('ceiling','analyst_ceiling'):expected=14500
        if case=='loss':ledger=[sale(2,9999,10)];expected=9999
        e={'observed_at':now,'catalog':{},'fees':{'seller_bps':100,'seller_fixed':10},
           'rules':{'storage_per_day_bps':100},'money':{'gas_reserve_wei':100,'credit_wei':1}}
        raw={'observed_at':now,'ledger_observed_at':now,'restock_received_at':now,
             'raw':{'restock':{'round':4,'now':100000},'ledger':ledger,
                    'catalog':[{'sku':'x','kind':'goods','list_price':14500 if case=='ceiling' else 25000}]}}
        if case=='clock_missing':raw.pop('restock_received_at')
        if case=='wrong_clock':raw['restock_received_at']=now+500
        quote={'status':'quoted','sku':'x','qty':1,'observed_at':now,'response':{'quote':'q1','expires_in':120,
               'total':10000,'goods':10000,'storage':0,'forum_fees':0,'units':[{'sku':'x','cost':10000,'kind':'goods','grade':'B'}]}}
        target={'sku':'x','qty':1,'min_grade':'B','max_total_credits':21000,'direct_request_count':1 if case=='no_demand' else 2,
                'pricing':{'expected_sale_price':14500 if case=='analyst_ceiling' else 20000,'basis':'synthetic repeated requests'}}
        profile={'profile':'turnover-v1','gas_credits':20,'seller_bps':100,'seller_fixed':10,'storage_bps':100,'sale_reference':'recent-v1'}
        if case=='unknown_reference':profile['sale_reference']='unknown'
        with tempfile.TemporaryDirectory() as tmp:
            previous=os.getcwd();os.chdir(tmp)
            try:
                d=Path('state/shop');d.mkdir(parents=True)
                for n,v in [('evidence.json',e),('evidence_raw.json',raw),('supply_quote.json',quote)]: (d/n).write_text(json.dumps(v))
                ns={};exec(compile(logic,'model_evaluator.py','exec'),ns)
                out=ns['run']({'_shop_policy':{'execution_pricing':profile,'analyst_plan':{'id':'p','targets':[target]}}},None)
                good=case not in ('conflict','no_demand','clock_missing','wrong_clock','unknown_reference','loss')
                assert out.get('status')==('evaluated' if good else 'rejected'),(case,out)
                saved=json.loads((d/'evidence.json').read_text())
                if good:
                    b=saved['catalog']['x']['estimate_basis']
                    assert b['reference_price']==expected and b['source']==source,(case,b)
                    assert b['sale_reference']=='recent-v1' and b['sale_seqs']==seqs,(case,b)
                    assert saved['money']==e['money']
                else:assert saved==e
                checks.append({'case':'recent_'+case,'passed':True})
            finally:os.chdir(previous)
    return checks


def food_clock_cases(logic):
    """Current market remaining life, not original shelf life or host wall time."""
    from types import SimpleNamespace
    now=100742;checks=[]
    for case in ('61h','48h','short','48h_plus','missing_clock','future_clock','old_clock',
                 'wrong_round','bool_clock','missing_expiry','nan_expiry','elapsed'):
        e={'observed_at':now-10,'catalog':{},'fees':{'seller_bps':100,'seller_fixed':210},
           'rules':{'storage_per_day_bps':1200},'money':{'gas_reserve_wei':2700,'credit_wei':1}}
        raw={'observed_at':now-10,'ledger_observed_at':now,'restock_received_at':now,
             'raw':{'restock':{'round':4,'now':100000},'ledger':[],
                    'catalog':[{'sku':'x','kind':'food','list_price':5000}]}}
        unit={'sku':'x','kind':'food','grade':'B','cost':1620,'supplied_at':100000,'expires_at':100000+61*3600}
        q={'status':'quoted','sku':'x','qty':1,'observed_at':now,'response':{
            'quote':'clock-test','expires_in':120,'total':1620,'goods':1620,'storage':0,'forum_fees':0,'units':[unit]}}
        target={'sku':'x','qty':1,'min_grade':'B','max_total_credits':2000,'direct_request_count':2,
                'pricing':{'expected_sale_price':3000,'basis':'two independent fixture inquiries'}}
        profile={'profile':'turnover-v1','gas_credits':247,'seller_bps':100,'seller_fixed':210,'storage_bps':1200}
        if case=='48h':unit['expires_at']=100000+172800
        if case=='short':unit['expires_at']=100000+172799
        if case=='48h_plus':unit['expires_at']=100000+172801
        if case=='missing_clock':raw.pop('restock_received_at')
        if case=='future_clock':raw['restock_received_at']=now+1
        if case=='old_clock':raw['restock_received_at']=now-901
        if case=='wrong_round':raw['raw']['restock']['round']=3
        if case=='bool_clock':raw['raw']['restock']['now']=True
        if case=='missing_expiry':unit.pop('expires_at')
        if case=='nan_expiry':unit['expires_at']=float('nan')
        if case=='elapsed':raw['restock_received_at']=now-10;unit['expires_at']=100000+172805
        with tempfile.TemporaryDirectory() as tmp:
            previous=os.getcwd();os.chdir(tmp)
            try:
                d=Path('state/shop');d.mkdir(parents=True)
                for name,value in [('evidence.json',e),('evidence_raw.json',raw),('supply_quote.json',q)]:
                    (d/name).write_text(json.dumps(value))
                ns={};exec(compile(logic,'model_evaluator.py','exec'),ns)
                ns['time']=SimpleNamespace(time=lambda:now)
                before={p.name:p.read_bytes() for p in d.iterdir()}
                out=ns['run']({'_shop_policy':{'execution_pricing':profile,'analyst_plan':{'id':'p','targets':[target]}}},None)
                good=case in ('61h','48h_plus')
                assert out.get('status')==('evaluated' if good else 'rejected'),(case,out)
                saved=json.loads((d/'evidence.json').read_text())
                assert saved['money']==e['money'],case
                if good:
                    item=saved['catalog']['x']
                    assert item['shelf_seconds']==(61*3600 if case=='61h' else 172801),(case,item)
                    assert item['estimate_basis']['holding_one_day']==195
                else:assert before=={p.name:p.read_bytes() for p in d.iterdir()},case
                checks.append({'case':'food_clock_'+case,'passed':True})
            finally:os.chdir(previous)
    return checks


def empty_stock_cases(logic):
    """Independent market-clock and empty-stock cost cases; no wallet/network."""
    from types import SimpleNamespace
    now=100742;checks=[]
    names=('empty','one_held','four_held','five_held','nine_held','ten_held','same_sku','same_sku_proven','two_same_proven','duplicate_held',
           'limit_missing','limit_wide','depth_wide','depth_bool','proven_not_list','sku_count_mismatch','ordinary','default_day','thin_day','food_61h','food_48h','food_short',
           'food_48h_plus','clock_missing','clock_future','clock_stale','clock_round','clock_bool',
           'expiry_missing','food_c','food_null','owned','reserved','count','count_bool','batch_missing',
           'period_bool','period_float','period_invalid','percent_bool','percent_invalid','over_cap')
    for case in names:
        e={'observed_at':now-10,'units':[],'catalog':{},'fees':{'seller_bps':100,'seller_fixed':210},
           'rules':{'storage_per_day_bps':1200},'money':{'gas_reserve_wei':2700,'credit_wei':1}}
        raw={'observed_at':now-10,'ledger_observed_at':now,'restock_received_at':now,
             'raw':{'restock':{'round':4,'now':100000},'ledger':[],
                    'catalog':[{'sku':'x','kind':'goods','list_price':5000}]}}
        unit={'sku':'x','kind':'goods','grade':'B','cost':1620}
        q={'status':'quoted','sku':'x','qty':1,'observed_at':now,'response':{
            'quote':'empty-trial','expires_in':120,'total':1620,'goods':1620,'storage':0,'forum_fees':0,'units':[unit]}}
        target={'sku':'x','qty':1,'min_grade':'B','max_total_credits':1655,'direct_request_count':2,
                'pricing':{'expected_sale_price':2300,'basis':'two independent fixture inquiries'}}
        costs={'profile':'turnover-v1','gas_credits':247,'seller_bps':100,'seller_fixed':210,
               'storage_bps':1200,'holding_seconds':21600,'min_profit_percent':5}
        batch={'enabled':True,'mode':'held-skus','status':'acquiring','held_units':0,'held_sku_count':0,
               'max_held_skus':10,'max_units_per_sku':2,'profitable_rebuy_skus':[]}
        pol={'execution_pricing':costs,'analyst_plan':{'id':'fixture','targets':[target]},'validation_batch':batch}
        if case in ('ordinary','default_day'):
            costs['holding_seconds']=86400;target['pricing']['expected_sale_price']=3000
            e['units']=[{'id':'other'}];batch.update(held_units=1,held_sku_count=1)
        if case=='default_day':costs.pop('holding_seconds')
        if case=='thin_day':costs['holding_seconds']=86400
        if case.startswith(('food','clock','expiry')):
            unit.update(kind='food',supplied_at=100000,expires_at=100000+61*3600)
            raw['raw']['catalog'][0]['kind']='food'
        if case=='food_48h':unit['expires_at']=100000+172800
        if case=='food_short':unit['expires_at']=100000+172799
        if case=='food_48h_plus':unit['expires_at']=100000+172801
        if case=='clock_missing':raw.pop('restock_received_at')
        if case=='clock_future':raw['restock_received_at']=now+1
        if case=='clock_stale':raw['restock_received_at']=now-901
        if case=='clock_round':raw['raw']['restock']['round']=3
        if case=='clock_bool':raw['raw']['restock']['now']=True
        if case=='expiry_missing':unit.pop('expires_at')
        if case=='food_c':unit['grade']='C'
        if case=='food_null':unit['grade']=None
        if case in ('owned','reserved'):e['units']=[{'id':'x','available':case=='owned'}]
        stock_counts={'one_held':1,'four_held':4,'five_held':5,'nine_held':9,'ten_held':10,'same_sku':1,
                      'same_sku_proven':1,'two_same_proven':2,'duplicate_held':2,'sku_count_mismatch':2}
        if case in stock_counts:
            n=stock_counts[case]
            e['units']=[{'sku':'other-'+str(i),'available':False} for i in range(n)]
            if case in ('same_sku','same_sku_proven'):e['units'][0]['sku']='x'
            if case=='two_same_proven':e['units'][0]['sku']=e['units'][1]['sku']='x'
            if case in ('duplicate_held','sku_count_mismatch'):e['units'][1]['sku']=e['units'][0]['sku']
            batch.update(held_units=n,held_sku_count=len({u['sku'] for u in e['units']}))
            if case=='sku_count_mismatch':batch['held_sku_count']=2
            if case in ('same_sku_proven','two_same_proven'):batch['profitable_rebuy_skus']=['x']
        if case=='limit_missing':batch.pop('max_held_skus')
        if case=='limit_wide':batch['max_held_skus']=11
        if case=='depth_wide':batch['max_units_per_sku']=3
        if case=='depth_bool':batch['max_units_per_sku']=True
        if case=='proven_not_list':batch['profitable_rebuy_skus']='x'
        if case=='count':batch['held_units']=1
        if case=='count_bool':batch['held_units']=False
        if case=='batch_missing':pol.pop('validation_batch')
        if case=='period_bool':costs['holding_seconds']=True
        if case=='period_float':costs['holding_seconds']=21600.0
        if case=='period_invalid':costs['holding_seconds']=3600
        if case=='percent_bool':costs['min_profit_percent']=True
        if case=='percent_invalid':costs['min_profit_percent']=1
        if case=='over_cap':target['max_total_credits']=1619
        with tempfile.TemporaryDirectory() as tmp:
            previous=os.getcwd();os.chdir(tmp)
            try:
                d=Path('state/shop');d.mkdir(parents=True)
                for name,value in [('evidence.json',e),('evidence_raw.json',raw),('supply_quote.json',q)]:
                    (d/name).write_text(json.dumps(value))
                ns={};exec(compile(logic,'model_evaluator.py','exec'),ns)
                ns['time']=SimpleNamespace(time=lambda:now)
                before={p.name:p.read_bytes() for p in d.iterdir()}
                out=ns['run']({'_shop_policy':pol},None)
                good=case in ('empty','one_held','four_held','five_held','nine_held','same_sku_proven','duplicate_held',
                             'ordinary','default_day','food_61h','food_48h_plus')
                assert out.get('status')==('evaluated' if good else 'rejected'),(case,out)
                saved=json.loads((d/'evidence.json').read_text())
                assert saved['money']==e['money'],case
                if good:
                    item=saved['catalog']['x'];basis=item['estimate_basis']
                    hours=86400 if case in ('ordinary','default_day') else 21600
                    assert basis['holding_seconds']==hours,(case,basis)
                    assert basis['holding_one_day']==195,(case,basis)
                    assert basis['holding_cost_credits']==(195 if hours==86400 else 49),(case,basis)
                    assert item['expected_net_profit_credits']==(698 if hours==86400 else 151),(case,item)
                    if case=='food_61h':assert item['shelf_seconds']==61*3600
                    if case=='food_48h_plus':assert item['shelf_seconds']==172801
                else:
                    assert before=={p.name:p.read_bytes() for p in d.iterdir()},case
                checks.append({'case':'empty_stock_'+case,'passed':True})
            finally:os.chdir(previous)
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

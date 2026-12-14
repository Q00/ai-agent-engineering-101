import json

def run(args,kit):
    rules=args.get('rules',[])
    limits=args.get('purchase_limits',{'total_qty':18,'per_sku_qty':2,'cost_total':250000})
    if not isinstance(rules,list): rules=[]
    if not isinstance(limits,dict): limits={'total_qty':18,'per_sku_qty':2,'cost_total':250000}
    policy={'updated':'2026-11-27','rules':rules,'purchase_limits':limits,'minimum_expected_profit':1500}
    with open('agent_policy.json','w',encoding='utf-8') as f:
        json.dump(policy,f,ensure_ascii=False,indent=2)
    return {'ok':True,'content':policy}

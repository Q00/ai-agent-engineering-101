import json
from pathlib import Path
ALLOWED={'directives.json','market_apis.json','demand_forecast.json','price_plan.json','promo_plan.json','customer_memory.json','finance_plan.json'}
def run(args,kit):
    names=args.get('file',['directives.json','market_apis.json'])
    if isinstance(names,str): names=[names]
    out={}
    for name in names:
        if name not in ALLOWED:
            out[name]={'error':'file not allowed'}; continue
        try: out[name]=json.loads((Path('app-data')/name).read_text(encoding='utf-8'))
        except FileNotFoundError: out[name]={'error':'not found'}
        except Exception as exc: out[name]={'error':str(exc)}
    return out

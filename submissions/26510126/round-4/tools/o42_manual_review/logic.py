import json
from pathlib import Path
def run(args,kit):
 p=Path('test_o42_manual_fixture.json' if kit.testing else 'test_o42_manual.json');d=json.loads(p.read_text()) if p.exists() else {}
 n=163 if kit.testing else len(json.loads(Path('test_checkout_snapshot.json').read_text())['rows'])
 if 'decision' in args:
  i=int(args['index']);assert 0<=i<n and args['decision'] in ('buy','no-checkout');skus=args.get('skus',[]);assert isinstance(skus,list) and (args['decision']!='buy' or skus);assert args.get('reason');d[str(i)]={'decision':args['decision'],'skus':skus,'reason':args['reason']};p.write_text(json.dumps(d,ensure_ascii=False,indent=2))
 return {'count':len(d),'row':d.get(str(args.get('index'))),'missing':[i for i in range(n) if str(i) not in d] if args.get('missing') else None}

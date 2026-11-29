import json
def run(args,kit):
 rows=json.load(open('test_compare_signing.json'));return [r for r in rows if (r['candidate'].get('ok') is False or r['live'].get('ok') is False or r['index'] in args.get('indices',[]))]

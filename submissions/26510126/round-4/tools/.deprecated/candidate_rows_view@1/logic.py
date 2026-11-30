import json
def run(args,kit):
 r=[x for x in json.load(open('test_o18_candidate_replay.json')) if x.get('new')]
 a=int(args.get('offset',0)); b=int(args.get('limit',3))
 return {'total':len(r),'rows':r[a:a+b]}

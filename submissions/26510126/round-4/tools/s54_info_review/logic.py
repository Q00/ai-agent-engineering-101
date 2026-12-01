import json
def run(args,kit):
 d=json.load(open('test_compare_signing.json',encoding='utf8')); r=d.get('rows',[]) if isinstance(d,dict) else d; o=int(args.get('offset',0)); n=min(20,int(args.get('limit',10)))
 return {'total':len(r),'rows':[{'index':x['index'],'text':x.get('text'),'live':x.get('live',{}).get('reply'),'candidate':x.get('candidate',{}).get('reply')} for x in r[o:o+n]]}

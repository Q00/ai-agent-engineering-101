import json,os

def run(args,kit):
 with open('test_o18_labels.json',encoding='utf-8') as f: d=json.load(f)
 if not isinstance(d,dict): raise ValueError('invalid labels')
 i=str(int(args['index'])); d[i]=str(args['label'])
 with open('test_o18_labels.json','w',encoding='utf-8') as f: json.dump(d,f,ensure_ascii=False)
 return {'index':i,'label':d[i],'count':len(d)}

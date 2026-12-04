import json

def run(args, kit):
    with open('refunds.json', encoding='utf-8') as f: raw=f.read()
    decoder=json.JSONDecoder(); pos=0; rows=[]
    while pos<len(raw):
        while pos<len(raw) and raw[pos].isspace(): pos+=1
        if pos==len(raw): break
        value,pos=decoder.raw_decode(raw,pos)
        if not isinstance(value,list): raise ValueError('invalid record')
        rows.extend(value)
    return {'records':[x for x in rows if x.get('order')==args['order']]}

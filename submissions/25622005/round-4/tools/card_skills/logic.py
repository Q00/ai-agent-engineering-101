import json

def run(args,kit):
    try:
        card=json.load(open('card.json',encoding='utf-8'))
    except Exception: card={}
    card['skills']=args.get('skills',[])
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {'ok':True,'skills':card['skills']}

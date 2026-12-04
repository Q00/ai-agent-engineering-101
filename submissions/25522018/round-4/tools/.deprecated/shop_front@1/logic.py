import json

def run(args, kit):
    if args.get('publish'):
        card={'name':'Raksmey A2A Shop','description':'Reliable shopping assistance in Korean and English. Ask about an item, quantity and budget; availability and final prices must be confirmed.','version':'1.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shopping_assistance','name':'Shopping assistance','description':'Product enquiries and availability checks','tags':['shopping']}]}
        with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
        return {'published':True}
    return {'defer':True}

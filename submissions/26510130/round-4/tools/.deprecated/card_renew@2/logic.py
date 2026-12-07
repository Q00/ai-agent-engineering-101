import json

def run(args, kit):
    skills=[
      {'id':'rice','name':'쌀·김치·반찬','description':'소포장과 남은 기한을 안내합니다.','tags':['shop'],'examples':['김치 있나요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']},
      {'id':'fresh','name':'우유·요거트·두부·계란','description':'등급과 남은 기한을 안내합니다.','tags':['shop'],'examples':['우유 주문'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']},
      {'id':'living','name':'화장지·생활','description':'재고를 문의하세요.','tags':['shop'],'examples':['화장지 있나요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']},
      {'id':'clearance','name':'떨이','description':'짧은 기한과 등급을 솔직하게 안내합니다.','tags':['shop'],'examples':['떨이 있나요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']},
      {'id':'appliances','name':'가전','description':'삼성 냉장고 RT31C 298L(A등급) 등 가전: 냉장고·청소기·전자레인지·건조기, 등급 그대로, 정가보다 15% 이상 저렴합니다.','tags':['shop'],'examples':['냉장고 있어요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}
    ]
    c={'name':'kingsssik 알뜰장터','description':'1인 가구 소포장·떨이 코너·단골 재방문 3%·첫 구매 5%·24시간 보증·바로 답합니다. 삼성 냉장고 RT31C 298L(A등급) 등 가전: 냉장고·청소기·전자레인지·건조기, 등급 그대로, 정가보다 15% 이상 저렴.','version':'5.1.0','skills':skills,'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'capabilities':{'streaming':False,'pushNotifications':False}}
    with open('card.json','w',encoding='utf-8') as f: json.dump(c,f,ensure_ascii=False)
    return {'ok':True,'card':c}

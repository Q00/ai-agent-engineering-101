import json

def run(args, kit):
    skills=[
      {'id':'rice','name':'쌀·김치·반찬','description':'소포장과 남은 기한을 안내합니다.','tags':['shop'],'examples':['김치 있나요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']},
      {'id':'fresh','name':'우유·요거트·두부·계란','description':'등급과 남은 기한을 안내합니다.','tags':['shop'],'examples':['우유 주문'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']},
      {'id':'living','name':'화장지·생활','description':'재고를 문의하세요.','tags':['shop'],'examples':['화장지 있나요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']},
      {'id':'clearance','name':'떨이','description':'짧은 기한과 등급을 솔직하게 안내합니다.','tags':['shop'],'examples':['떨이 있나요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']},
      {'id':'appliances','name':'가전: 냉장고·청소기·전자레인지·건조기','description':'등급 그대로, 원가 처분 가격으로 판매합니다.','tags':['shop'],'examples':['냉장고 있어요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}
    ]
    desc='kingsssik 살림가게. 지금 파는 것: 삼성 냉장고 RT31C 298L 원가 처분 약 39.6만, LG 디오스 전자레인지 약 13.7만, LG 싸이킹 청소기 약 10.6만, 쌀 2kg, 취나물, 크리넥스 24롤, 하와이 코나 커피, 군산 칼국수, 고구마스틱 과자. 품목명을 보내면 실제 등급·남은 기한·가격과 서명된 결제서를 바로 드립니다. 첫 구매 5%, 단골 3%, 24시간 보증.'
    card={'name':'kingsssik 알뜰장터','description':desc,'version':'5.1.0','skills':skills,'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'capabilities':{'streaming':False,'pushNotifications':False}}
    with open('card.json','w',encoding='utf-8') as f:
        json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}

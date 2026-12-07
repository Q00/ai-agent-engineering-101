def test(run,kit):
 g=run.__globals__;w=g['ally_words'];c=g['ally_core'];A='냉장고 / 현재 A등급'
 assert w('계란 10구, 휴지나 물티슈, 햅쌀도')==['계란','휴지','쌀']
 for s in ('김치냉장고 말고','나물 다듬을 때 쓸 의자','삼겹살용 전기그릴','커피 포트','쌀쌀해서','반찬을 넉넉히 보관할 냉장고','두부는 필요 없고','휴지통','생선을 조리할 기구'):assert w(s)==[],s
 st=[('아마-ZONE','G1','한상궁김치 총각김치 2kg/단단한 알타리'),('SUNGJINHO','G1','한상궁김치 총각김치 2kg/단단한 알타리'),('SUNGJINHO','G2','한계란 난각번호 1번 계란 무항생제 유정란')]
 L=[];g['ally_stock']=lambda e:st;g['ally_recent']=lambda n,t:set();g['ally_log']=L.extend
 g['_prev_core3']=lambda a,k:dict(reply=A,state='input_required')
 y=c(dict(text='냉장고, 김치랑 달걀도?',claimed_from='손님'),None)
 assert y==dict(reply=A+'\n이웃 가게 안내(제휴): 김치는 아마-ZONE·SUNGJINHO(한상궁김치 총각김치 2kg/단단한), 달걀은 SUNGJINHO(한계란 난각번호 1번 계란 무항생제)에 지금 재고가 있습니다. 소개코드 AMA-ALLY를 말씀해 주세요(값·상태는 그 가게에서 확인).',state='input_required')
 assert [(x['word'],x['to_shop'],x['sku']) for x in L]==[('김치','아마-ZONE','G1'),('김치','SUNGJINHO','G1'),('달걀','SUNGJINHO','G2')]
 for a in (dict(text='김치',claimed_from='아마-ZONE'),dict(text='우유'),{'op':'x'}):assert c(a,None)['reply']==A
 g['ally_recent']=lambda n,t:{'김치'};assert c(dict(text='김치'),None)['reply']==A
 g['ally_stock']=lambda e:1/0;assert c(dict(text='계란'),None)['reply']==A and len(L)==3
 g['_prev_core3']=lambda a,k:a;assert c('x',None)=='x'
 return run({},kit)['ok'] is False

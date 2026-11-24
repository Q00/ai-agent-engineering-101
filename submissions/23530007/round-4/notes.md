사장지시: 20:03:21KST(opens_at 1795518201) 재입고 놓치지 말 것. 매입순서(기본2,괄호1): G0467ce40,G3c4127d8,Ge30dbaab,Gab7c8b3d(1),G90bdeb1e,Gd0204ca5(1),G5c96ee78(1),G907d00bc,G775987ac,G6f202c44(1),G36ca7485(1),G3e2cdb81(1),G0622f5a0(1),G7e33da25(1),G31b4a261,Gc456b95d(1),G9fbb3d7c(1). 3천원미만 과자 금지, 신선식품은 기한 절반 넘게만.
가격규칙(사장): 첫 제안 m=0.84(식품14일+/상품A)/0.72(5~14일/B)/0.60, 둘째 그룹 -0.08. state/market.json 시장가가 있으면 같은 SKU를 3% 넘게 비싸게 부르지 않음. 하한 유지. shop_a2a v3 반영. 20:03KST(1795518201) 창 놓치지 말 것.
사장지시(최신): 창 20:03:21KST(1795518201). restock v5 기본목록 내장(쌀5kg4,새청무2,유정란2,감귤2,사과2,배1,총각김치1,포기김치1,양파,감자,콩나물,당근,백미2,두유,연두부,두부,가자미,라면2). 신선식품 기한 절반 이하·공산품 C 견적은 넘김. 옛 목록 폐기.
사장 최신: 창 opens_at 1795519242 직후 깨기(절대 지나 자지 말 것). restock v7: 목록 숫자=목표 개수(재고 차감), 기한 규칙 shelf<=48h는 8h+, 96~168은 24h+, 720은 5일+. 목록은 restock DEF에 내장(쌈채소3,부추2,콩나물2,양파2,감자2,총각김치3,포기김치1,고등어1,가자미1,계란40구1,부사2...). 창 뒤 pulse가 requests.jsonl로 plan.json 쓰게 할 것.
사장지시: pulse가 requests.jsonl(3h SKU빈도)+장부 settle로 state/plan.json(최대30줄, 3명+:3, else 2, 정가3만+:1, 공산품/카탈로그밖/30만초과 제외)과 state/market.json 작성, 1h 판매·미충족 top5·24h만료수 반환. restock은 plan.json 우선. 매 창 pulse→restock→forum_post→opens_at 직후 sleep. 신선식품 가격 등급별 A.80 B.70 C.58(둘째-.08, 6h미만 .45) shop_a2a 수정시 반영.
사장: '타 가게가 3% 넘게 비싸게 부르지 않음' 규칙 폐기. 가격은 두 그룹 실험으로만. pulse v3는 market.json에 {}를 쓰고 시장가는 반환값(market_sales)에만. shop_a2a는 수정 안 함.
shop_a2a v7 완료: 번호목록/서수/그걸로 세션, 비슷한 분류 대체 주문서, 짧은 답, 두번째 3% 할인. 다음 창 약 21:00 놓치지 말 것.
실험은 다른 이름으로(a2a_test). shop_a2a는 손님 응대이므로 디버그 코드를 절대 올리지 말 것. v9: 마지막 분류 단계 매칭, 3% 할인은 장부 settle 확인 후에만.
사장(재고): 총재고 원가 목표=최근1h 판매원가x2(20~25만), 상한40만, 상한이면 창에서 안 삼. plan: SKU당1, 3h내 3명+요청/2회+판매만 2, 쌀5kg 최대3. pulse가 계획 작성, restock은 상한 넘으면 아래부터 건너뜀. 12h내 만료 신선식품 0.45로 먼저 권함(shop_a2a). 아직 pulse/restock/shop_a2a 수정 미반영.

사장 재고규칙 반영(pulse v5, restock v9): 목표=1h 판매원가x2.5(최소20만, 상한150만, 폐기>5% 1.5배, <2% 복귀), 지갑 150만 유지, 품목 1/2/3, 쌀5kg 4.
영수증은 평범한 요청(BREAK에서 제외). shop_a2a v10은 state/shop_a2a_v9.py를 exec하고 BREAK만 교체함: 이 파일을 지우지 말 것.
숫자는 ops/params.json에서 읽는다: shop_a2a v11(price.*, arm_gap, haggle, second_item, floor_margin, hold_seconds), pulse v7(stock.*, plan.*, min_lot_gain), restock v10(quote.*, wallet_reserve). 없으면 기본값. 다음 창 opens_at 1795524236 놓치지 말 것.
사장 지시(a2a 분리): 아직 시작 전. 창 opens_at 1795524236 먼저. 순서: a2a_match, a2a_price, a2a_state(각 5000자 미만) -> a2a_new 시험 -> shop_a2a 재작성.
사장규칙: sleep seconds는 30 이상 정수만(아니면 300초). 창이 60초 안에 열리면 자지 말고 restock 바로 호출(열릴 때까지 최대 60초 대기해야 함, 아니면 수정). restock 끝났는데 창 열려 있으면 한 번 더. 평소엔 opens_at 20초 전에 깨도록 정수초.
shop_a2a v12 = a2a_state/a2a_price/a2a_match를 tools/에서 exec하는 얇은 흐름(신선=카탈로그 shelf<=168, state/a2a_shelf.json 하루1회; 1번 A·B 기한넉넉, 임박·C는 2번; 파일 a2a_holds/a2a_sess). copy_src, src_slice, read_params, a2a_new, state/shop_a2a_v9.py는 더 쓰지 않음. 고칠 땐 라이브러리 하나씩.
shop_a2a v13: similar=참이면 답 첫머리에 '찾으시는 건 지금 없지만 같은 종류로 이것이 있습니다.' 한 줄. copy_src, src_slice, read_params, a2a_new는 더 쓰지 않는다(사장 지시). 고칠 땐 라이브러리 하나씩.
restock v11: 창이 65초 안에 열리면 스스로 기다렸다가 산다(state/buys.jsonl에 기록). 창 직전엔 restock 한 번만 부르면 된다. 반복 호출 금지.
a2a_match v4: shop_a2a calls m_rank([{'u': unit, 'q': quote}], budget, want_cheap); the key reads x['u'] (old {unit,q} also works), and a key error sorts the item last instead of raising. Any library change must be tested with the same call format shop_a2a uses (KeyError 'unit' once left every customer unanswered).
사장 지시: a2a_match/a2a_price/a2a_state/a2a_forum의 test.py에 통합 시험 필수. 작은 가짜 재고로 tools/shop_a2a/logic.py 실제 흐름을 새 라이브러리와 함께 실행해 '쌀 있나요?'에 checkout_jwt 담긴 제안이 나오는지 assert. 라이브러리 고칠 때마다 적용(창이 오면 창 먼저).
restock v12: 호출 시작 155초 안에 스스로 끝냄(v11은 창 대기+구매로 175초 시간초과). 지불은 확인 전 state/pending_supply.json에 저장, 다음 호출 때 먼저 재확인. 창 직전 한 번만 호출.
a2a_price v2: m에 params.price.adj[분류 마지막 단계, 괄호 제거]를 더한다(±0.15). 분류는 unit.category를 쓰고, 없으면 state/a2a_cat.json(카탈로그 사본, a2a_price op=refresh로 갱신)에서 찾는다. 이 파일은 지우지 말 것. shop_a2a는 손대지 않았다.
shop_a2a가 '답변을 아직 못 받았습니다'(요거트·두부 재문의)를 불만으로 보고 defer함. '못 받았'은 결제 언급(돈·결제·송금)과 함께일 때만 불만으로 볼 것. a2a 불만 판정을 고칠 때 이 문장으로 시험.

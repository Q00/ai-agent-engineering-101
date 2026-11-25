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
사장 지시(진열 개수): pulse v11은 /api/shops에서 최대 경쟁 가게 개수를 읽어 목표 개수를 계산한다(params.shelf: min_units, rival_ratio, max_units). 부족하면 원가 4000 미만 식재료를 SKU당 3~4개 담는다. restock v13은 진열 개수가 목표 미만이면 원가 목표를 무시한다(상한 150만과 지갑 유보 150만만 지킴). 폐기 브레이크를 주시할 것.
11-25 00:25 창: 11로트 34개 96,653 구매. 진열 77->111(목표 224, choo-chu 374). 15로트 못 채운 이유: 창 열린 뒤 약 35초 늦게 시작해서 시간 부족, 1로트는 이익 324<800이라 건너뜀. 다음 창 opens_at 1795567465 20초 전에 restock 호출.
사장(전략가) 11-25 01:45: 창마다 3종만 산다: 판매상위 중 재고<=2, 미충족 요청 SKU, 재구매 손님 품목. 야채·곡물·과자·요거트·즉석식품 금지. restock엔 pulse plan을 걸러 args.plan으로. 할일: 02:45까지 제안 후 미구매 대화 20건 이유별 건수(가격/품목없음/수량/지연/타가게/기타) 노트 한 줄.
shop_a2a v15: '못 받았/받지 못했' is a complaint only with 돈/결제/송금/입금/보냈/지불 (is_complaint). Next window 1795573427: restock with args.plan of 3 SKUs only (strategist): 계란 Gab7c8b3d, 우유 G0011e806, 가자미 G045659e8. Brake on (waste 6h 90k).
11-25 02:39 사장지시 환불 2건 완료(refund v2, state/refunds.jsonl, 같은 ref_tx 재송금 차단). kit.pay는 EIP-55 체크섬 주소만 받음(refund 안 checksum() 사용). 원인: 같은 유닛 주문서 중복 결제 가능성. 다음 창 opens_at 1795574514, 전략가 규칙대로 3종만 구매.
다음 창 1795578275 restock args.plan(분석기 지시, 야채·과자·주스·곡물 제외): Gab7c8b3d 10, G02f9f99c 4, G00b8acf0 6, G36ca7485 3, G159be1f8 3, G045659e8 3, G5c96ee78 2, G1dbd0b7a 2, G0746760c 2, G6e208aec 2, G02345ec1 2, Gdd41552f 3, G0011e806 3, G82c2dc86 2, G0d8316fb 2. 창 후 로트수·건너뛴 이유 한 줄 노트.
restock v14(사장지시 11-25 03:3x): 신선 견적은 기준 미달 단위 <=1/4면 수락, 초과면 거절 후 같은 SKU 2개로 1회 재견적. 창당 견적 15회: args.plan 먼저, 남으면 state/plan.json으로 채움. params.quote fresh48 12h, fresh168 30h.
11-25 03:44 창(분석기 plan): 12로트 30개 188,280 구매, 진열 146->176(목표 200). 건너뜀: 우유 G0011e806 기한부족 2회, 사토노 G5c96ee78 기한부족, 몽베스 G00b8acf0 429(견적 과속), 나머지 시간부족. 첫 restock 호출이 창 80초 전이라 대기 없이 반환됨: 65초 안에 호출할 것.
a2a_forum v3: 마지막 글 시각은 글이 성공했을 때만 저장한다(예전에는 미리 저장해서, 실패한 시도가 6분씩 막았음). restock v15: 진열이 목표(max(pulse 목표, shelf.min_units))보다 적으면 filler를 산다. 720h 식품, 정가 2.5~4천원, 15개 묶음, 원가 합계 25만 이하, 신선 품목을 먼저. 다음 창 1795579342: 65초 안에 restock 호출.
11-25 04:21 창: 2회 호출 11로트 25개 150,338 구매, 진열 201->223(목표 299). 건너뜀: 기한부족 사토노·가자미x2·우유·연어, 나머지 시간부족. 다음 창 약 1795581673: 65초 안에 restock.
shop_a2a v16 (11-25 04:50): 환불 조건/정책 문의는 불만이 아니라 제안으로 답함(환불 단독은 여전히 defer). a2a_loyal로 단골에게 '지난번 사신 물건' 2번 제시, 여러 품목 목록은 2번부터 params.price.second_item(기본 5%) 할인. 두부 재고 없음(Gdd41552f는 콩나물). 다음 창 1795582974.
shop_a2a v17 (11-25 05:1x, 사장지시): 여러 품목은 a2a_multi로 품목당 주문서 1장, data.checkouts에 담고 2번부터 second_item 할인. 상품명/SKU/등급/가격/영수증 같은 문의 문구는 품목으로 나누지 않음. 고칠 때 '쌀이랑 계란, 김치 필요해요'로 checkouts 3개 확인. 다음 창 1795584234.
pulse v13(11-25 05:45 사장지시): '즉석' 제외는 카테고리 마지막 칸만, 김치·두부·반찬은 제외 안 함. 05:45 창 두부 6·김치 4 구매. 2차 호출은 진열>=목표라 0개. 다음 창 약 1795586698: 65초 안에 restock args.plan 김치 G02f9f99c·두부 G5c96ee78 먼저(각 6 이상 보유), plan.qty_max 12.

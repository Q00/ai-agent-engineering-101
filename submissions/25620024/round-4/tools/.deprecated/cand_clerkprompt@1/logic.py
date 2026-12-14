def run(args, kit):
    return {"candidate":"cand_clerkprompt","base":"clerkprompt","scope":"품목 없음 대체 후보 지시","instruction":"재고 조회 결과에서 미예약 판매분 중 고객이 허용한 품목군과 명시한 형태·포장 조건을 모두 충족하는 후보를 최대 한 개만 안내한다. 해당 후보가 없으면 품절만 답한다.","exclusions":["둥굴레차에 커피 제안 금지","약과에 쌀 제안 금지","총각김치 말고 요청에 총각김치 제안 금지"],"evaluation":{"metric":"f_missing_rate","baseline":"최근 6시간","success":"0.31 이하","duration_hours":3}}

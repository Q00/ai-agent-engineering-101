def learning_snapshot(now,units,prices):
    cache=read("../meta/agent/cache/learning/observation.json",{})
    if not cache or not cache.get("ts",0)<=now<cache.get("expires",0):
        return {}
    version=hashlib.sha256(json.dumps(sorted((u["unit"],u["sku"],u["grade"],prices.get(u["unit"],{}).get("price")) for u in units)).encode()).hexdigest()[:16]
    return cache if cache.get("version")==version else {}


def learned_view(screen,cache,now,opened,count,forecast):
    """Compress existing labels to pay for observed evidence. Preserve every action."""
    if not cache or now>=ROUND_END:
        return screen
    lines=screen.splitlines()
    extra=[]
    estimates=cache.get("forecast",{})
    def prediction(sku,grade):
        p=estimates.get(sku+"/"+grade)
        return f"보정 하/중 {p['low']:g}/{p['mid']:g} n{p['n']}" if p else ""
    for i,line in enumerate(lines):
        if ' → ' in line and ' → price ' not in line: continue
        if line.startswith("마감 전 재고 비우기"):
            line=line.replace("마감 전 재고 비우기 · 마감까지 ","마감 ").replace("식품 처분 바닥 전환까지 ","식품 전환 ").replace("매입 중단까지 ","매입중단 ").replace(" · "," ")
        if line.startswith(("6h 찾았는데 없음(후보)","판매 가능·카드 누락/가격차")):
            for sku in re.findall(r"/(G[0-9a-f]{8})",line):
                line=re.sub(r"(?<=\) )[^,]+?/"+sku,sku,line)
                line=re.sub(r"(?<=, )[^,]+?/"+sku,sku,line)
                line=re.sub(r"(?<=가격차 )[^,]+?/"+sku,sku,line)
        if line.startswith("공급 ") and " · 현금 " in line:
            line=line.replace("지금 열림 · 닫힘까지 ","열림 잔여").replace(" · "," ").replace("현재 ","")
        if line.startswith("현금 "):
            line=line.replace("크레딧","").replace(" · "," ").replace("까지 현금 "," 현금").replace("다음 시각 ","다음 ").replace("열림까지 ","개장 ").replace("지금 열림","열림").replace("닫힘까지 ","종료 ")
        if line.startswith("단골 답장에 냉장고"):
            line="냉장고 별도 안내 가능(문의 답변 뒤 단골별 1회)"
        if line.startswith("품절 답장은 원래 문의"):
            line="품절은 먼저 답하고 타상품 희망자만 냉장고 별도 안내"
        if "마감까지 예상 판매" in line and forecast:
            r=forecast[0]
            new=prediction(r["sku"],r["grade"])
            if new:
                line=f"{r['sku']}/{r['grade']} 보유{r['held']} 마감판매 {new}"
        if line.startswith("대기 0 vs 마지막 매입"):
            line=line.replace("대기 0 vs 마지막 매입 Δ원 하단/중앙","대기0 대비 마지막 매입 Δ원(24h외삽 하/중)").replace(" · "," ")
        if "24h판매n=" in line and "마감수요" in line:
            match=re.search(r" ([ABC]) 24h판매",line)
            call=next((s for s in lines[i+1:] if " → buy " in s),"")
            sku=re.search(r'"sku":\s*"(G\w+)"',call)
            if match and sku:
                pred=prediction(sku[1],match[1])
                if pred:
                    line=re.sub(r"24h판매n=\d+ 마감수요≈[\d.]+/[\d.]+",f"마감{pred}",line)
            line=line.replace("24h판매n=","24h×").replace("마감수요≈","외삽").replace(" 보유"," ")
        if "남을 예상" in line and " → price " in line:
            m=re.search(r"(G\w+) ([ABC]) 보유 (\d+)",line)
            if m:
                pred=prediction(m[1],m[2])
                if pred:
                    line=re.sub(r" · 24h 판매 \d+ · 남을 예상 [\d.]+ · 현재 최저 ",f" 마감{pred} 최저",line)
        if line.startswith("단골 이력 마지막 반영") and any(t>=now for t,*_ in cache.get("due",[])):
            line=""
        if line:
            lines[i]=line
        else:
            lines[i]=""
    lines=[s for s in lines if s]
    if len("\n".join(lines))>len(screen):
        return screen
    state=("창 열림" if opened else "창 닫힘")+"·재고 "+("30 이상" if count>=30 else "30 미만")
    cases=cache.get("cases",{}).get(state,{})
    pair=[]
    for k in ("success","failure"):
        e=cases.get(k)
        if e:
            pair.append(e["action"]+(f" 후{e['minutes']}분 판매{e['sales']}" if k=="success" else " 오류"))
    if pair: extra.append("유사 "+" / ".join(pair))
    for t,name,sku,held in cache.get("due",[]):
        if 0<=t-now<=3600 and re.fullmatch("[가-힣a-zA-Z0-9_-]{1,22}",name):
            stamp=datetime.fromtimestamp(t,tz=KST).strftime("%H:%M")
            extra.append(f"단골≈{stamp} {name} {sku} "+(f"재고{held}" if held else "품절"))
            break
    for p in cache.get("prices",[])[:1]:
        rates="/".join(f"{r['revenue_h']}·{r['margin_h']}" for r in p["keep_change"])
        extra.append(f"{p['item']} {6*p['band']}시대 유지/변경 매출·마진/h {rates}")
    advice=cache.get("advice",{})
    if advice.get("version")==cache.get("version") and advice.get("ts",0)<=now<advice.get("expires",0):
        for role,label in (("response","미응 재고"),("forum","게시 재고차"),("buy","결품 수요"),("price","잔량 위험")):
            if role=="buy" and now>=PURCHASE_CUTOFF:
                continue
            targets=advice.get(role+"_review",[])
            if targets:
                extra.append(label+" "+targets[0])
    for s in extra:
        if len("\n".join(lines+[s]))<=len(screen):
            lines.append(s)
    return "\n".join(lines)


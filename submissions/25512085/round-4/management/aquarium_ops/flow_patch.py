"""Add hash-bound visit attribution and a non-personal operational summary."""
from release import W, R, P, A, source, install, change, between

PIN = "1d6634d88982c6a6242e4e42c252659b653ca2e0fbc996e8737a538da8eeccf6"
HTML = "ef672411c4075325"


def candidate():
    text = source(W/"customer_flow_feed.py", PIN)
    text = change(text, "def _classify_session(msgs):", "import onj_kpi as kpi\n\ndef _classify_session(msgs):")
    text = between(text, "    quoted = any(", "    no_item =", '''    quoted = any(kpi.checkout(m) for m in msgs)
''')
    text = between(text, "    # Resolve our own sealed settles", "    # Index settles by buyer",
                   '''    own_events = kpi.ledger(PROJ, now, _get_json)
    now = int(time.time())
    stats = kpi.metrics(PROJ, own_events, now)
    verified = {r["checkout_hash"]:r["seq"] for r in own_events
                if r["kind"]=="settle" and r.get("checkout_hash")}
    taken = set()
''')
    text = change(text, "    for buyer, msgs in sessions:",
                  "    for buyer, msgs in sorted(sessions, key=lambda pair: pair[1][0]['ts'], reverse=True):")
    text = between(text, "        our_settles = [", "        if our_settles:", '''        seqs = {verified.get(kpi.checkout(msg)) for msg in msgs}
        our_settles = [r for r in settles_by_buyer.get(buyer, [])
                       if r["seq"] in seqs and r["seq"] not in taken]
        other_settles = [r for r in cand_settles if r["seq"] not in taken and r["shop"]!="온종일마트"
                         and not str(r["shop"]).startswith("http") and r["ts"] >= t_start]
        taken.update(r["seq"] for r in our_settles)
        if not our_settles and other_settles:
            taken.add(other_settles[0]["seq"])
''')
    text = change(text, "    tmp.replace(OUT_PATH)", '''    tmp.replace(OUT_PATH)
    kpi.write(PROJ/"app/store-presence/owner-summary.json", stats)''')
    return text


def page():
    text = source(A/"customer-flow/index.html", HTML)
    for a,b in [("구매 없음","구매 미확인"),("견적 후 이탈","결제서 첨부 후 미정산"),("다른 가게 이동률","타점 후속 구매율"),
                ("{tot}명","{tot}회"),("}명 타점 구매","}회 타점 구매"),("}명 미구매","}회 미확인"),
                ("결제서 발급 $","결제서 첨부 $"),("}명 우리","}회 우리"), ("단순 문의 후 이탈","문의 후 미확인"),
                ("우리 매장 비공개 정산은 checkout_audit과 자동 매칭됩니다.",
                 "자점 구매는 첨부 해시와 정산이 일치할 때만 연결합니다. 비공개 건은 연결하지 않습니다. 타점 구매는 방문 후 20분 이내의 공개 정산으로, 동일 상품 구매를 보장하지 않습니다.")]:
        text = text.replace(a,b)
    return text


def deploy(apply=False):
    files = [(W/"onj_kpi.py",(R/"onj_kpi.py").read_bytes(),None),
             (W/"customer_flow_feed.py",candidate(),PIN),
             (A/"customer-flow/index.html",page(),HTML)]
    for p,src,pin in files:
        install(p,src,pin,apply=apply)

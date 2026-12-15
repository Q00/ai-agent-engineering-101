"""Build on the installed operator version. No change to the issuer or payment tool."""
from pathlib import Path
from release import W,A,install,source,change
V=Path(__file__).resolve().parent
FLOW="8876a2684000eea4"
BOARD="8e4035ec5c8d8f2a"
REVIEW="90de10ec4b9da123"


def feed():
    code=source(W/"customer_flow_feed.py",FLOW)
    # A sealed receipt has no public buyer. Match by validated invoice only.
    code=change(code, "    taken = set()",'''    sealed = {r["seq"]:dict(seq=r["seq"],ts=r["ts"],shop=kpi.SHOP,
                  name="비공개 정산",price=None) for r in own_events if r.get("verified_private")}
    taken = set()''')
    code=change(code,'        taken.update(r["seq"] for r in our_settles)',
                '''        our_settles.extend(sealed[seq] for seq in sorted(seqs-{None})
                           if seq in sealed and seq not in taken
                           and t_start-60 <= sealed[seq]["ts"] <= t_end+125)
        taken.update(r["seq"] for r in our_settles)''')
    code=change(code,'"sealed_settles_excluded": sealed_cnt,',
                '''"sealed_settles_excluded": stats["private_unknown"],
        "sealed_matched": stats["private_confirmed"],''')
    return code


def page():
    html=source(A/"customer-flow/index.html",BOARD)
    html=change(html, '${(s.dest_price||0).toLocaleString()}원</span>',
                '${s.dest_price==null ? "" : s.dest_price.toLocaleString()+"원"}</span>')
    line=next(s for s in html.splitlines() if "비공개 건은 연결하지 않습니다." in s)
    return change(html,line,'''        `자점 구매는 첨부 해시와 정산을 대조합니다. 지난 24시간 비공개 정산 중 ${DATA.sealed_matched||0}건의 실물과 가격을 확인했고 ${DATA.sealed_settles_excluded||0}건은 미확인입니다. 타점은 방문 후 20분 이내의 공개 정산만 집계하며 동일 상품인지 알 수 없습니다.`;''')


def candidates():
    src=source(W/"restock_demand_review.py",REVIEW)
    src=change(src,"    adjusted = unit - carry - spoilage",
               """    # The guide already includes 6h carry. Food still gets an expiry stress test.
    adjusted = (min(profit-carry,forecast) if forecast is not None else profit-carry) - spoilage""")
    src=change(src,"    unit = min(profit, forecast) if forecast is not None else profit\n","")
    return src


def build():
    return [(W/"onj_accounts.py",(V/"onj_accounts.py").read_bytes(),None),
            (W/"onj_network.py",(V/"onj_network.py").read_bytes(),None),
            (W/"onj_economy.py",(V/"onj_economy.py").read_bytes(),None),
            (W/"onj_kpi.py",(V/"onj_kpi.py").read_bytes(),"8449f130227a8714"),
            (W/"customer_flow_feed.py",feed(),FLOW),
            (W/"restock_demand_review.py",candidates(),REVIEW),
            (A/"customer-flow/index.html",page(),BOARD)]


def deploy(apply=False):
    files=build()
    for file,blob,pin in files:
        install(file,blob,pin)
    if apply:
        for file,blob,pin in files:
            install(file,blob,pin,apply=True)

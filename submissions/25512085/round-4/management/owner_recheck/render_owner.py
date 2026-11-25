"""Render the aggregate only. Static page; no operational secrets, JS, form or action endpoint."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

from oracle import three

LABEL = {"pass":"통과", "fail":"실패", "unverified":"미확인", "needs_confirmation":"변경 재확인 요청"}
BASIC = {"normal":"정상 구매", "late_retry":"같은 주문을 81초 뒤 재시도", "replay":"같은 주문을 1초 뒤 재전송",
         "independent":"다른 주문에서 같은 상품 구매", "changed_request":"같은 주문에서 다른 상품으로 변경"}
MORE = {"recovery":("첫 결제서 미수신", "추가 서명 없이 원래 결제서를 다시 사용"),
        "qty":("같은 상품의 총수량 1 → 2", "유효 예약과 결제 정보가 모두 2개에 대응"),
        "grade":("같은 상품의 등급 B → A", "B 예약을 남기지 않고 A 1개로 변경"),
        "concurrent":("같은 구매 요청 두 건이 겹침", "예약 1개, 새 결제서 1건. 초기화 후 3회 확인")}


def require(condition):
    if not condition:
        raise ValueError("invalid or inconsistent acceptance evidence")


def num(v):
    require(type(v) is int and -1 <= v <= 16)
    return str(v)


def observed(case, row):
    if row["status"] == "unverified":
        return "필요한 관측 없음"
    if case=="concurrent":
        t=row["trials"]
        require(len(t)==3 and three(t)==row["status"])
        def cell(r):
            if not r.get("overlap"):
                return "미확인"
            return f"{num(r['signatures'])}건/{num(r['active_units'])}개"
        return "서명/예약(1·2·3회): "+", ".join(cell(r) for r in t)
    if case=="recovery":
        require(type(row["original_returned"]) is bool)
        return ("원래 결제서 반환" if row["original_returned"] else "원래 결제서 미반환")+(
            f" · 재응답 결제서 {num(row['returned_tickets'])}건, 총 서명 {num(row['signatures'])}건")
    if case=="grade":
        require(type(row["old_B_active"]) is bool)
        return ("기존 B 예약 남음" if row["old_B_active"] else "기존 B 예약 없음")+(
            f" · 유효 예약 {num(row['active_units'])}개, 변경 응답 결제서 {num(row['returned_tickets'])}건")
    return f"유효 예약 {num(row['active_units'])}개, 변경 응답 결제서 {num(row['returned_tickets'])}건"


def render(raw):
    q=json.loads(raw)
    require(q["schema"]==1 and q["base_version"]==11 and q["applied"] is False and q["new_model_calls"]==0
            and q["artifacts_unchanged"]==11 and q["source"]=="0e6b0cfb6b36e7f315368d914712ee15ee5c17299231e75be76a496d2630ed93"
            and q["candidate"]=="2c62bede9223180769b12490b50410b69ccc83749bef405e648f6f42d5c1df8d"
            and set(q["calibration"])==set(MORE))
    require(q["prior_reproduced"] is (q["prior"]==q["rerun"]))
    for side in ("baseline","candidate"):
        require(set(q["rerun"][side])==set(BASIC) and set(q["supplement"][side])==set(MORE))
    def rows(cases, values, extra=False):
        output=[]
        for k,title in cases.items():
            name=title[0] if extra else title
            out=f'<tr data-case="{k}"><th scope="row">{name}'+(f"<small>{title[1]}</small>" if extra else "")+"</th>"
            for side in ("baseline","candidate"):
                v=values[side][k]
                grade=v["status"] if extra else v
                require(grade in LABEL)
                out+=f'<td data-result="{grade}"><b>{LABEL[grade]}</b>'+(
                      f"<small>{observed(k,v)}</small>" if extra else "")+"</td>"
            output.append(out+"</tr>")
        return "\n".join(output)
    r=q["rerun"]; s=q["supplement"]
    scores=[(sum(x=="pass" for x in r[side].values()),sum(x["status"]=="pass" for x in s[side].values()))
            for side in ("baseline","candidate")]
    good=(scores[1]==(5,4) and q["prior_reproduced"] and all(x=="pass" for x in q["calibration"].values()))
    known_failure="fail" in r["candidate"].values() or any(v["status"]=="fail" for v in s["candidate"].values())
    verdict="점장 승인 검토 가능 (미반영)" if good else "운영 반영 보류" if known_failure else "추가 확인 필요"
    when=datetime.fromtimestamp(q["completed"],timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S KST")
    matched="일치" if q["prior_reproduced"] else "불일치"
    calib=sum(v=="pass" for v in q["calibration"].values())
    header='<thead><tr><th scope="col">시험</th><th scope="col">운영 v11의 사본</th><th scope="col">기존 Sol 후보</th></tr></thead>'
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>점장 보고 · 판매 응대 검증</title>
<style>:root{{color-scheme:light dark;font:16px/1.6 system-ui,sans-serif}}body{{max-width:53rem;margin:auto;padding:1rem}}
h1{{font-size:1.65rem}}h2{{font-size:1.18rem;margin:1.5rem 0 .3rem}}table{{width:100%;border-collapse:collapse}}
td,th{{text-align:left;vertical-align:top;padding:.4rem;border-bottom:1px solid #888}}small{{display:block;font-weight:400}}
.verdict{{border-inline-start:.28rem solid currentColor;padding:.35rem .75rem}}code{{overflow-wrap:anywhere}}a{{color:LinkText}}</style></head>
<body><nav><a href="../index.html">← 샵 내부관리</a> · <a href="./index.html">앞선 모의시험 기록</a></nav>
<main><h1>점장 보고: 판매 응대 후보를 운영에 적용할 수 있는가?</h1>
<p class="verdict"><strong>{verdict}</strong><br>기존 후보: 기본 모의시험 {scores[1][0]}/5, 추가 검증 {scores[1][1]}/4 통과.
같은 기준으로 운영 v11의 사본은 각각 {scores[0][0]}/5, {scores[0][1]}/4 통과.</p>
<p>확인 시각: {when}. 실제 고객 주문이나 송금 없이 기존 두 사본에 같은 입력을 사용했습니다. 모델 재호출 0회. 운영 판매 도구는 변경하지 않았습니다.</p>
<h2>1. 기존 모의시험 재실행</h2><p>보관한 이전 결과와 {matched}했습니다.</p>
<table>{header}<tbody>{rows(BASIC,r)}</tbody></table>
<h2>2. 추가 검증</h2><p>격리 환경의 정상 대조군: {calib}/4 통과. 변경 주문은 같은 상품의 총수량·등급을 바꾸는 요청입니다.</p>
<table>{header}<tbody>{rows(MORE,s,True)}</tbody></table>
<p>동시 시험은 두 격리 프로세스가 같은 가상 예약 저장소를 사용했습니다. 전체 호출 시간이 겹쳤는지 확인했습니다.
세 번의 관측만으로 모든 실행 순서에서 예약이 안전하다거나 운영 결제가 성공한다고 단정할 수 없습니다.</p>
<h2>점장 판단 기준</h2><p>중복 서명을 막는 것과 분실한 결제서를 다시 제공하는 것은 다른 조건입니다.
수량·등급 변경도 같은 요청의 반복으로 막아서는 안 됩니다. 필수 항목이 실패하면 운영 반영을 보류합니다.
후보를 수정하면 기존 시험과 추가 시험을 모두 다시 보고합니다. 전부 통과해도 운영 반영에는 별도 승인이 필요합니다.</p>
<details><summary>검증 근거</summary><p>판매 코드·권한, 보관한 원본·후보, 모델 호출 기록과 이전 보고서 등 11개 파일의 해시와 수정 시각이 실행 전후 일치했습니다.</p>
<p>운영 소스: <code>{q['source']}</code><br>검증 후보: <code>{q['candidate']}</code><br>집계 SHA-256: <code>{sha256(raw).hexdigest()}</code></p></details>
</main></body></html>
"""


if __name__=="__main__":
    source,out=map(Path,sys.argv[1:])
    with out.open("x",encoding="utf8",newline="\n") as f:
        f.write(render(source.read_bytes()))

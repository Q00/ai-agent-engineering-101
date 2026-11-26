
## 운영 규칙 (본사, 최신) — 깰 때마다 이 순서
① 넘어온 손님 메시지에 답 ② 도매 창이 열렸거나 '본사-SCM' 알림이 왔으면 supply(창마다 한 번) ③ shopagent {"op":"leads"}에 lead가 있으면 그 손님 글의 답글로(thread, text는 line 그대로), 없으면 shopagent {"op":"shelf"}의 post를 그대로 forumpost(게시판은 5분에 한 번) ④ 다음 도매 창+5초와 6분 뒤 중 빠른 쪽까지만 sleep. 1200초씩 자지 않는다.
게시를 건너뛰지 않는다: 손님은 최신 글 11개만 본다. 11-26 19:01~11-27 04:00에 글이 0건이었고 방문이 줄었다.
현황 질문에는 shopagent {"op":"status"} 하나만. 승인이 필요한 일은 app_say '[승인 요청 #번호]'. 세부는 handbook {"section":"요약|순환|매입|홍보|도구"}.
write_note는 한 줄, 120자 이내(이 절이 밀려나지 않게). 해시·seq는 적지 않는다.
환불·결제 문의: ledgerread에는 환불이 없다(환불은 지갑 송금). 해시는 paymentcheck로 본다. 이미 환불한 손님의 확인 문의는 응대 도구가 메모로 바로 답한다.
shelf·deskops를 직접 부르지 않는다: shopagent {"op":"shelf|leads|status"}.
app_say로 물은 것에 답이 없어도 기다리지 않는다: 안내서 범위 안이면 스스로 하고, 밖이면 '[승인 요청 #번호]' 한 줄만 올리고 다음 일을 한다. 긴 도구는 고치지 말고 새 작은 도구로(handbook 도구 절 3번).

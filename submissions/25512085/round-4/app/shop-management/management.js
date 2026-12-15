(() => {
  "use strict";
  const $ = k => document.getElementById(k);
  const text = (id, value) => { $(id).textContent = value; };
  const n = v => Number.isSafeInteger(v) && v >= 0;
  const signed = v => Number.isSafeInteger(v) ? `${v>0?"+":""}${v.toLocaleString("ko-KR")}` : "미확인";
  const num = v => n(v) ? v.toLocaleString("ko-KR") : "미확인";
  const fmt = new Intl.DateTimeFormat("ko-KR",{timeZone:"Asia/Seoul", month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"});
  const stamp = v => n(v) && v>0 && v<=8640000000000 ? `${fmt.format(v*1000)} KST` : "미확인";
  const safe = v => typeof v === "string" && v.length <= 180 ? v : "";
  const states = {current:"동기화 완료",catching_up:"원장 동기화 중",backoff:"서버 재시도 대기",error:"원장 확인 불가"};
  const labels = {model_confirmed:"모델 검토 완료",model_unconfirmed:"모델 응답 미검증",budget_wait:"호출 예산·간격 대기",response_priority:"응대 우선 대기",await_evidence:"근거 대기",running:"모델 검토 중"};
  const line = (id,s) => {const li=document.createElement("li"); li.textContent=s; $(id).append(li);};
  let data=null, syncClock=null, busy=false, displayKey="";
  const now = () => syncClock ? syncClock[0]+(performance.now()-syncClock[1])/1000 : Date.now()/1000;
  function paint() {
    const ok = !document.hidden && data?.schema===1 && n(data.updated) && now()>=data.updated && now()-data.updated<=300;
    const ready=ok && data.source?.state==="current" && n(data.source.as_of) && now()>=data.source.as_of && now()-data.source.as_of<=300;
    const key=JSON.stringify([ok,ready,data?.updated]);if(displayKey===key)return;displayKey=key;
    for(const id of ["deals","delivery","summary","adviser","reviews"])text(id,"");
    if(!ok){text("status","최신 보고서 미확인 (연결·인증·5분 유효기간 확인)");return;}
    text("status",`${stamp(data.updated)} · ${states[data.source?.state]||"미확인"} · 원장 ${num(data.source?.through_seq)}번까지`);
    if(!ready){text("summary","최신 원장과 대조할 때까지 수치를 숨깁니다.");return;}
    const b=data.book||{};
    text("summary",`R4 자점 귀속 정산 ${num(b.count_settled)}건 · 개별 이익 확인 ${num(b.count_margined)}건 · 확인분 합계 ${signed(b.known_margin_sum)}크레딧`);
    for(const row of (Array.isArray(b.latest)?b.latest:[]).slice(0,12)){
      line("deals",`정산 #${num(row.settle_seq)} · ${stamp(row.settled_at)} · 판매가 ${num(row.price)} / 판매자 수수료 ${num(row.fee)} / 순수령 ${num(row.net)} / 개별 원가 ${num(row.cost)} / 거래이익 ${signed(row.margin)} 크레딧`);
    }
    const e=data.events||{};
    text("delivery",`최근 24시간 기록 · 결제서 표시가 있는 응답을 키트가 대기 요청에 넘김 ${num(e.sent)}건 (단위 미식별 ${num(e.sent_unkeyed)}건) / 넘기지 못함 ${num(e.failed)}건 · 식별된 단위 중 정산 미대조 ${num(e.unmatched_units)}개 · 로그 판독 ${e.complete?"기록 범위 내 완료":"부분/미확인"}`);
    const a=data.advice||{};
    text("adviser",`${labels[a.state]||"근거 대기"}${n(a.decision_at)?` · ${stamp(a.decision_at)}`:""}`);
    for(const q of (Array.isArray(a.items)?a.items:[]).slice(0,6))line("reviews",`${q.selected===true?"모델 우선 제안":"규칙 후보"}: ${safe(q.title)} — ${safe(q.test)}`);
  }
  async function refresh(){
    if(busy||document.hidden)return;busy=true;
    const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),8000);
    try{
      const r=await fetch("./data/status.json",{cache:"no-store",credentials:"same-origin",redirect:"error",signal:controller.signal});
      if(!r.ok)throw Error();const clock=Date.parse(r.headers.get("Date"))/1000, at=performance.now();
      data=await r.json();syncClock=Number.isFinite(clock)&&clock>0?[clock,at]:null;
    }catch{data=null;}finally{clearTimeout(timeout);busy=false;displayKey="";paint();}
  }
  document.addEventListener("visibilitychange",()=>{data=null;displayKey="";paint();if(!document.hidden)void refresh();});
  window.addEventListener("pageshow",()=>{data=null;displayKey="";paint();void refresh();});
  setInterval(paint,2000);setInterval(refresh,20000);void refresh();
})();

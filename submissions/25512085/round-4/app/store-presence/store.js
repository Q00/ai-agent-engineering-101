"use strict";
const labels = Object.freeze({
  reply_sent:"답장 전달",
  checkout_sent:"결제서가 담긴 답장 전달",
  request_closed:"닫혔거나 찾을 수 없는 요청",
  checkout_not_delivered:"결제서 답장 미전달"
});
const counters = ["delivered_reply","delivered_checkout","closed_or_missing"];
function interpret(feed, now){
  const bad = {state:"unavailable",events:[],counts:null};
  if(!feed || feed.schema!==1 || feed.coverage!=="model_reply_only" || feed.window_minutes!==60 ||
     !Number.isSafeInteger(now) || !Number.isSafeInteger(feed.generated_at) ||
     !feed.counts || !Array.isArray(feed.events) || feed.events.length>20 ||
     !counters.every(k=>Number.isSafeInteger(feed.counts[k]) && feed.counts[k]>=0) ||
     feed.counts.delivered_checkout>feed.counts.delivered_reply) return bad;
  if(now-feed.generated_at>90 || feed.generated_at-now>10) return {...bad,state:"stale"};
  const events=feed.events;
  if(!events.every((e,i)=>e && Object.hasOwn(labels,e.kind) && Number.isSafeInteger(e.ts) &&
      e.ts<=feed.generated_at && e.ts>=feed.generated_at-3600 && (i===0 || e.ts<=events[i-1].ts))) return bad;
  return {state:"ready",events,counts:feed.counts,generated:feed.generated_at};
}
if(typeof module!=="undefined") module.exports={interpret};
if(typeof document!=="undefined"){
  const fmt=new Intl.DateTimeFormat("ko-KR",{timeZone:"Asia/Seoul",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"});
  const get=id=>document.getElementById(id);
  function render(view){
    for(const key of counters) get(key).textContent=view.counts===null?"—":view.counts[key].toLocaleString("ko-KR")+"건";
    const status=view.state==="ready"
      ? "갱신 "+fmt.format(view.generated*1000)+" KST · "+(view.events.length?"최근 "+view.events.length+"건 표시":"기록된 모델 답장이 없습니다.")
      : view.state==="stale" ? "최신 기록을 확인할 수 없어 수치를 숨겼습니다." : "응대 기록을 아직 확인할 수 없습니다.";
    if(get("freshness").textContent!==status) get("freshness").textContent=status;
    const list=view.events.map(e=>{
      const li=document.createElement("li"), t=document.createElement("time"), text=document.createElement("span");
      t.dateTime=new Date(e.ts*1000).toISOString();
      t.textContent=fmt.format(e.ts*1000);
      text.textContent=labels[e.kind];
      li.append(t,text);return li;
    });
    get("events").replaceChildren(...list);
  }
  let cached=null, running=false;
  const now=()=>Math.floor(Date.now()/1000);
  async function refresh(){
    render(interpret(cached,now()));
    if(running || document.hidden) return;
    running=true;
    const ctl=new AbortController(), timeout=setTimeout(()=>ctl.abort(),8000);
    try{
      const res=await fetch("./presence.json",{credentials:"same-origin",cache:"no-store",redirect:"error",signal:ctl.signal});
      if(!res.ok || !res.headers.get("Content-Type")?.startsWith("application/json")) throw new Error();
      const raw=await res.text();
      if(raw.length>8192) throw new Error();
      cached=JSON.parse(raw);
    }catch{cached=null;}
    finally{clearTimeout(timeout);running=false;render(interpret(cached,now()));}
  }
  refresh();
  setInterval(refresh,15000);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden) refresh();});
}

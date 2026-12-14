// apbar.js: 사장님 승인 요청을 화면 맨 위 팝업으로 고정한다(미니앱 홈·현황판 공용). 대화가 아래로 흘러가도 답하기 전에는 사라지지 않는다.
// 열린 요청 = 지점장의 "[승인 요청 #id]" 가운데, 지점장이 받은 "[승인 답] #id"가 아직 없는 것.
// 보이는 대화(최근 200줄) + /monitor.json의 approvals(피드가 전체 대화에서 5분마다 뽑음)를 합친다.
// 답이 "busy" 줄을 받았다면 키트가 그 답을 버린 것이므로(miniapp.py post_chat) 아직 열린 것으로 본다.
(() => {
  const BUSY = "(the agent is busy; ask again)", RQ = /^\[승인 요청 #([^\]\s]+)\]\s*([\s\S]*)$/;
  const css = `#apbar{position:fixed;z-index:9999;top:calc(8px + env(safe-area-inset-top));left:8px;right:8px;max-width:744px;margin:0 auto;
  background:#fff7df;border:3px solid #2b2b28;border-radius:14px;box-shadow:0 6px 0 #2b2b28,0 12px 30px rgba(0,0,0,.25);font:15px/1.45 "Noto Sans KR","Apple SD Gothic Neo",system-ui,sans-serif;color:#23231f}
#apbar .top{display:flex;align-items:center;gap:8px;padding:10px 12px;background:#d9452f;color:#fff;border-radius:10px 10px 0 0;font-weight:800}
#apbar .top span{flex:1}#apbar .top button{min-height:36px;padding:0 12px;border-radius:999px;border:2px solid #fff;background:transparent;color:#fff;font-weight:700;cursor:pointer}
#apbar .list{max-height:55vh;overflow:auto;padding:8px 12px 12px;display:grid;gap:10px}
#apbar .it{border:2px solid #2b2b28;border-radius:10px;padding:10px;background:#fffdf6}
#apbar .it b{display:block;font-size:.8rem;color:#85502f}#apbar .it .tx{white-space:pre-wrap;margin:4px 0 8px}
#apbar .it small{display:block;color:#6b6a60;font-size:.75rem;margin-bottom:6px}
#apbar .it .warn{color:#d9452f;font-weight:700}
#apbar input{width:100%;box-sizing:border-box;font:inherit;font-size:16px;padding:8px 10px;border:2px solid #2b2b28;border-radius:10px;margin-bottom:8px}
#apbar .btns{display:flex;gap:8px}#apbar .btns button{flex:1;min-height:44px;border-radius:10px;border:2px solid #2b2b28;font-weight:800;cursor:pointer;background:#fffdf6}
#apbar .btns .yes{background:#2a7d59;color:#fff}
#apbar .close{margin-top:8px;width:100%;min-height:36px;border-radius:10px;border:2px dashed #6b6a60;background:transparent;color:#6b6a60;font-weight:700;cursor:pointer}
#apbar.min{left:auto;right:12px;max-width:none;border-radius:999px}#apbar.min .list{display:none}#apbar.min .top{border-radius:999px}`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
  const bar = document.createElement("div"); bar.id = "apbar"; bar.hidden = true; bar.setAttribute("role", "alertdialog"); bar.setAttribute("aria-label", "사장님 승인 요청");
  document.body.appendChild(bar);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  let closed = new Set(), feed = [], chat = [], sent = {}, minimized = false, seenIds = "", baseTitle = document.title, drawn = "";
  function openOnes() {
    const ans = new Map();
    chat.forEach((m, i) => {
      const a = m.who !== "agent" && m.who !== "kit" && /^\[승인 답\] #([^\]\s]+) /.exec(String(m.text || ""));
      if (a && (chat[i + 1] || {}).text !== BUSY) ans.set(a[1], i);
    });
    const out = new Map();
    // 피드는 서버가 이미 순서까지 따져 뽑았다. 다만 화면 대화에서 피드 이후에 답한 것은 바로 지운다.
    const lastReq = {}; chat.forEach((m, i) => { const r = m.who === "agent" && RQ.exec(String(m.text || "")); if (r) lastReq[r[1]] = i; });
    for (const f of feed) if (!(ans.get(f.id) > (lastReq[f.id] ?? -1))) out.set(f.id, {id: f.id, text: f.text, at: f.at});
    // 답 뒤에 같은 #id로 다시 물으면(예: 원 거래 해시 요청) 새 질문이므로 다시 띄운다
    chat.forEach((m, i) => { const r = m.who === "agent" && RQ.exec(String(m.text || "")); if (r && (ans.get(r[1]) ?? -1) < i) out.set(r[1], {id: r[1], text: r[2], at: out.get(r[1])?.at || ""}); else if (r) out.delete(r[1]); });
    return [...out.values()].filter(o => !closed.has(o.id));
  }
  function draw() {
    const open = openOnes(), ids = open.map(o => o.id).join(",");
    if (ids !== seenIds) { if (open.some(o => !seenIds.split(",").includes(o.id))) minimized = false; seenIds = ids; }
    document.title = (open.length ? `(${open.length}) 승인 요청 · ` : "") + baseTitle.replace(/^\(\d+\) 승인 요청 · /, "");
    if (!open.length) { bar.hidden = true; drawn = ""; return; }
    const key = JSON.stringify([open, sent, minimized]);
    if (key === drawn) return;
    // 입력 중인 의견은 다시 그려도 남긴다
    const notes = {}; bar.querySelectorAll(".it").forEach(el => notes[el.dataset.id] = el.querySelector("input").value);
    drawn = key; bar.hidden = false; bar.classList.toggle("min", minimized);
    bar.innerHTML = `<div class="top"><span>사장님 승인을 기다리는 요청 ${open.length}건</span><button type="button" class="fold">${minimized ? "펼치기" : "나중에"}</button></div>
      <div class="list">${open.map(o => `<div class="it" data-id="${esc(o.id)}"><b>승인 요청 #${esc(o.id)}</b>${o.at ? `<small>${esc(o.at)}</small>` : ""}
      <div class="tx">${esc(o.text)}</div>${sent[o.id] ? `<small class="warn">${esc(sent[o.id])}</small>` : ""}
      <input placeholder="의견 (선택)" aria-label="승인 의견" autocomplete="off" value="${esc(notes[o.id] || "")}">
      <div class="btns"><button type="button" class="no">거절</button><button type="button" class="yes">승인</button></div>
      <button type="button" class="close">이미 처리됨 · 지점장에게 보내지 않고 닫기</button></div>`).join("")}</div>`;
  }
  bar.addEventListener("click", async e => {
    if (e.target.closest(".fold")) { minimized = !minimized; drawn = ""; return draw(); }
    const c = e.target.closest(".close");
    if (c && window.miniapp && window.miniapp.save) {
      const id = c.closest(".it").dataset.id;
      // 닫으면 목록이 당겨 올라와 다음 카드를 잘못 누르기 쉽다(12-12 강정숙 건). 한 번 더 묻는다.
      if (!confirm(`#${id} 요청을 닫을까요?\n지점장에게는 아무것도 보내지 않고 이 화면에서만 숨깁니다.`)) return;
      c.disabled = true;
      try {
        const now = (await window.miniapp.load("ap_closed")) || {};
        const ids = [...new Set([...(now.ids || []), ...closed, id])].slice(-200);
        await window.miniapp.save("ap_closed", {ids, at: Date.now() / 1000});
        closed = new Set(ids);
      } catch (err) { sent[id] = "닫지 못했습니다. 잠시 뒤 다시 눌러 주세요."; }
      drawn = ""; return draw();
    }
    const b = e.target.closest(".yes,.no"); if (!b || !window.miniapp) return;
    const it = b.closest(".it"), id = it.dataset.id, note = it.querySelector("input").value.trim();
    it.querySelectorAll("button").forEach(x => x.disabled = true);
    sent[id] = "보내는 중…"; drawn = ""; draw();
    try {
      const r = await window.miniapp.chat(`[승인 답] #${id} ${b.classList.contains("yes") ? "승인" : "거절"}${note ? " · 의견: " + note : ""}`, "사장님");
      sent[id] = r && r.reply ? "" : "지점장이 다른 일을 하느라 받지 못했습니다. 잠시 뒤 다시 눌러 주세요.";
    } catch (err) { sent[id] = "보내지 못했습니다. 잠시 뒤 다시 눌러 주세요."; }
    drawn = ""; draw();
  });
  async function pullFeed() {
    try { const r = await fetch("/monitor.json?" + Date.now(), {cache: "no-store"}); if (r.ok) feed = (await r.json()).approvals || []; } catch (e) {}
    draw();
  }
  if (window.miniapp) window.miniapp.onState(v => { chat = v.chat || []; if (!baseTitle && document.title) baseTitle = document.title; draw(); });
  async function pullClosed() { try { if (window.miniapp && window.miniapp.load) closed = new Set(((await window.miniapp.load("ap_closed")) || {}).ids || []); } catch (e) {} drawn = ""; draw(); }
  pullClosed(); pullFeed(); setInterval(pullFeed, 60000); setInterval(pullClosed, 60000);
})();

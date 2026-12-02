// 채팅 첫 화면(미리보기): 기다리는 허락, 대화, 보내기 칸. ?view=ally 는 동맹 보기 코드로 연 상태(POST 403)를 보여 준다.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ally = new URLSearchParams(location.search).get("view") === "ally";
  const who = { agent: "에이전트", owner: "나", claude: "Claude" };

  document.addEventListener("shopdata", (e) => {
    const d = e.detail;
    if (!d) { $("log").innerHTML = '<li class="sys">대화를 읽지 못했어요. 잠시 뒤 새로 고쳐 보세요.</li>'; return; }
    if (d.sample) { $("sample").hidden = false; $("sampletext").textContent = "대화는 3세대 화면을 보이려고 지어 둔 예예요."; }

    const cs = d.consents || [];
    if (cs.length) {
      $("consents").hidden = false;
      $("consents").insertAdjacentHTML("beforeend", cs.map((c) => `<div class="consent panel" data-id="${esc(c.id)}">
          <p class="c-lab">허락을 기다려요 <span class="num">${esc(c.at)}</span></p>
          <p class="c-what">${esc(c.what)}</p><p class="c-why">${esc(c.why)}</p>${c.scope ? `<p class="c-scope">범위: ${esc(c.scope)}</p>` : ""}
          ${ally ? '<p class="c-why">동맹 보기에서는 답할 수 없어요.</p>' : `<div class="c-act"><button type="button" class="ghost" data-a="no">거절</button><button type="button" class="btn" data-a="yes">허용</button></div>`}
        </div>`).join(""));
      $("consents").addEventListener("click", (ev) => {
        const b = ev.target.closest("button[data-a]"); if (!b) return;
        const card = b.closest(".consent"), yes = b.dataset.a === "yes", keep = card.innerHTML;
        let t = 5;
        card.innerHTML = `<p class="c-lab" role="status">${yes ? "허용" : "거절"}을 <span class="num" id="cd">${t}</span>초 뒤에 전해요</p><div class="c-act"><button type="button" class="ghost" data-undo>되돌리기</button></div>`;
        card.querySelector("[data-undo]").focus();
        const iv = setInterval(() => {
          t -= 1; const cd = card.querySelector("#cd"); if (cd) cd.textContent = t;
          if (t <= 0) { clearInterval(iv); window.miniapp?.consent(card.dataset.id, yes);
            card.innerHTML = `<p class="c-lab" role="status">${yes ? "허용했어요" : "거절했어요"}. 에이전트에게 전했어요.</p>`;
            const badge = $("chatbadge"); if (badge) badge.hidden = true; }
        }, 1000);
        card.querySelector("[data-undo]").addEventListener("click", () => { clearInterval(iv); card.innerHTML = keep; card.querySelector("button[data-a]")?.focus(); });
      });
    }

    let html = "", lastWho = "";
    for (const m of d.chat) {
      if (m.day) html += `<li class="day"><span>${esc(m.day)}</span></li>`;
      const gap = m.who !== lastWho ? " turn" : ""; lastWho = m.who;
      html += `<li class="msg ${esc(m.who)}${gap}"><span class="sr-only">${who[m.who]}: </span><p>${esc(m.text)}</p>
        <span class="stamp">${m.who === "claude" ? "by Claude " : ""}<span class="num">${esc(m.at)}</span></span></li>`;
    }
    $("log").innerHTML = html;

    if (ally) {
      $("composer").hidden = true; $("allynote").hidden = false;
    }
  });

  $("composer").addEventListener("submit", (e) => {
    e.preventDefault();
    const t = $("msg").value.trim(); if (!t) return;
    const now = new Date(), at = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
    $("log").insertAdjacentHTML("beforeend", `<li class="msg owner"><span class="sr-only">나: </span><p>${esc(t)}</p><span class="stamp"><span class="num">${at}</span></span></li>`);
    $("msg").value = ""; window.miniapp?.chat(t);
    $("log").lastElementChild.scrollIntoView({ block: "end" });
  });
  $("msg").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); } });
})();

"use strict";
(() => {
  const el = id => document.getElementById(id);
  if (!el("owner-strip")) return;
  const fmt = n => Number.isFinite(n) ? n.toLocaleString("ko-KR") : "—";
  const stamp = value => new Date(value * 1000).toLocaleTimeString("ko-KR", {
    timeZone: "Asia/Seoul", hourCycle: "h23", hour: "2-digit", minute: "2-digit"
  });
  const counters = [["stat_visit","visitors","명"],["stat_price","attachments","건"],
                    ["stat_paid","hour_settled","건"],["stat_issue","hour_busy","건"]];
  const display = (key, value) => { el("owner-" + key).textContent = value; };
  function cards(id, rows) {
    const container = el("owner-" + id);
    const offset = container.scrollTop;
    container.replaceChildren(...rows.map(([heading, ...notes]) => {
      const row = document.createElement("div");
      for (const [i,label] of [heading,...notes].entries()) {
        const node = document.createElement(i ? "span" : "strong");
        node.textContent = label;
        row.append(node);
      }
      return row;
    }));
    container.scrollTop = offset;
  }
  const signed = value => (value > 0 ? "+" : "") + fmt(value);
  function profitWindows(d) {
    const panel = el("owner-profit-panel");
    if (!panel) return;
    const rows = d.profit_windows || [];
    panel.hidden = !rows.length;
    if (!rows.length) return;
    const components = p => "판매 " + fmt(p.sales) + "건 · 마진 " + signed(p.margin)
      + " · 보관료 " + fmt(p.storage) + " · 폐기 " + fmt(p.expired)
      + " · 송금비 " + fmt(p.network) + (p.fees ? " · 사입 수수료 " + fmt(p.fees) : "")
      + (p.waiting ? " (영수증 " + fmt(p.waiting) + "건 추정)" : "");
    el("owner-profit-rows").replaceChildren(...rows.map(w => {
      const tr = document.createElement("tr");
      const th = document.createElement("th");
      th.scope = "row";
      th.textContent = w.hours + "시간";
      tr.append(th);
      for (const value of [w.recent.net,w.impact,w.change]) {
        const td = document.createElement("td");
        td.textContent = signed(value);
        if (value > 0) td.dataset.positive = "";
        if (value < 0) td.dataset.loss = "yes";
        tr.append(td);
      }
      tr.lastElementChild.className = "profit-change";
      return tr;
    }));
    const waiting = rows.some(w => w.impact == null || w.change == null);
    display("profit-note","어제 같은 시간의 이익이 빠지면 제외 효과는 −, 손실이 빠지면 +입니다. "
      + "24시간 증감은 각 구간 시작 시점과 비교합니다."
      + (waiting ? " — 는 기록·원가·영수증 확인 중입니다." : "")
      + (rows.some(w => w.recent.waiting) ? " 최근 손익에 송금비 추정치가 포함됩니다." : ""));
    cards("profit-detail",rows.map(w => {
      const label = stamp(d.profit_asof-w.hours*3600) + " ~ " + stamp(d.profit_asof);
      return [w.hours + "시간 · " + label + " · 청구 손익 " + signed(w.recent.net),
        components(w.recent),
        w.excluded ? "24시간 집계에서 빠진 손익 " + signed(w.impact == null ? null : w.excluded.net)
          + " · 제외 효과 " + signed(w.impact) : "어제 같은 구간의 기록을 수집 중입니다.",
        ...(w.excluded ? ["어제 같은 구간 · " + components(w.excluded)] : []),
        "24시간 손익 증감 " + signed(w.change)
        + (w.change != null && w.change !== w.recent.net+w.impact ? " (영수증 합계 반올림 반영)" : "")];
    }));
  }
  function estimateNotes(v) {
    if (!v) return [];
    return [
      "판매 마진 " + signed(v.margin) + " · 재매입 원가 상승 " + fmt(v.replacement)
      + " · 예상 마진 " + signed(v.expected_margin),
      "보관 " + fmt(v.carry) + (v.hours ? " (" + fmt(v.hours) + "시간)" : "")
      + " · 폐기 " + fmt(v.spoilage) + " · 송금 " + fmt(v.network)
      + (v.review_discount ? " · 수요 검토 차감 " + fmt(v.review_discount) : "")
    ];
  }
  function evidence(d) {
    profitWindows(d);
    const windows = d.windows || [];
    const day = windows.find(r => r.hours === 24);
    const recent = windows.find(r => r.hours === 6);
    const pct = v => Number.isFinite(v) ? fmt(v)+"%" : "대조 중";
    display("period",fmt(d.period_net));
    el("owner-period").dataset.loss = d.period_net < 0 ? "yes":"no";
    display("conversion","결제 전환 " + pct(day?.conversion_pct));
    display("speed","6시간 응답 중앙값 " + fmt(recent?.median) + "초");
    display("private","비공개 정산 확인 " + fmt(d.private_confirmed) + "건 · 미확인 " + fmt(d.private_unknown) + "건");
    display("accrual","판매 마진 " + fmt(d.margin) + " · 기간 보관료 추정 " + fmt(d.storage_estimate)
      + " · 이 중 미청구 추정 " + fmt(d.storage_tail));
    if (el("owner-network")) display("network", Number.isFinite(d.network_total)
      ? "사입 네트워크 비용 " + fmt(d.network_total) + " 반영 · 영수증 " + fmt(d.network_confirmed)
        + "건 확인 " + fmt(d.network_actual)
        + (d.network_waiting ? " · 미확인 " + fmt(d.network_waiting) + "건은 건당 " + fmt(d.network_next) + " 추정" : "")
        + " · 다음 사입 예상 " + fmt(d.network_next)
      : "사입 네트워크 비용 확인 중");
    cards("cohorts",windows.map(w => [
      "최근 " + w.hours + "시간 · 결제 전환 " + pct(w.conversion_pct),
      "대상 " + fmt(w.eligible) + "건 중 정산 " + fmt(w.converted) + "건 · 대조 대기 " + fmt(w.waiting) + "건",
      "응답 중앙값 " + fmt(w.median) + "초 · 90백분위 " + fmt(w.p90) + "초 · 시간 초과 " + fmt(w.timeouts) + "회"
    ]));
    const plan = d.plan || {};
    const targets = plan.targets || [];
    const holds = targets.filter(r => r.cap === 0).length;
    const reduced = targets.filter(r => r.cap > 0 && r.cap < r.base).length;
    display("limits",plan.active ? "사입 보류 " + holds + "종 · 축소 " + reduced + "종 · 청산 검토" : "사입 보류 중 · 근거 확인");
    display("mode",plan.active ? (plan.limited ? "기간 적자로 신규 후보는 최대 2종, 각 1개로 제한합니다." :
      "최근 24시간 판매와 폐기를 반영해 목표 보유량을 조정합니다.") :
      "점주 설정이나 재고·정산 정보를 확인할 때까지 추가 발주를 보류합니다.");
    cards("clearance",(d.stock_current ? plan.clearance || [] : []).map(c => [
      c.name + " · C등급",
      "현재 " + fmt(c.price) + " · 검토가 " + fmt(c.review_price) + " (미적용)",
      "시간당 보관료 " + fmt(c.hourly) + " · " + fmt(c.wait_h) + "시간 예상 " + fmt(c.forecast_cost),
      "판매 시점을 약 " + fmt(c.break_even_h) + "시간 앞당기면 인하액을 보전합니다. 동일 등급 시장 판매 " + fmt(c.market_sales) + "건"
    ]));
    cards("targets",targets.slice().sort((a,b) => a.cap-b.cap || b.expired-a.expired).map(r => [
      r.name + " · " + (r.source === "owner" ? "고정" : "추천") + " " + fmt(r.base) + " → " + fmt(r.cap) + "개",
      r.reason + " · 재고 " + fmt(r.held) + " · 판매 " + fmt(r.sold) + " · 폐기 " + fmt(r.expired),
      "다음 1개 추정 이익 " + signed(r.profit) + " · 전환 " + fmt(r.wins) + "/" + fmt(r.views),
      ...estimateNotes(r.economics)
    ]));
  }
  function render(d) {
    const notice = el("owner-notice");
    const age = Date.now() / 1000 - d?.generated_at;
    const fresh = age >= -10 && age <= 240;
    for (const [id, key, suffix] of counters) {
      if (el(id)) el(id).textContent = fresh ? fmt(d[key]) + suffix : "—";
    }
    el("owner-ledger").hidden = !fresh;
    if (!fresh) {
      notice.hidden = false;
      notice.dataset.urgent = "yes";
      notice.textContent = "영업 집계가 지연돼 수치를 숨겼습니다. 다음 갱신 때 다시 확인합니다.";
      return;
    }
    display("time", stamp(d.generated_at) + " 기준 · 한국 시간");
    display("rank", fmt(d.shops) + "개 매장 중 " + fmt(d.rank) + "위");
    display("cash", fmt(d.balance));
    display("revenue", fmt(d.revenue));
    display("net", fmt(d.net));
    evidence(d);
    el("owner-net").dataset.loss = d.net < 0 ? "yes" : "no";
    display("loss", fmt(d.storage + d.expired));
    display("sales", "정산 " + fmt(d.sales) + "건 · 입고 " + fmt(d.stock_in) + "개");
    display("stock", d.stock_current ? "재고 " + fmt(d.skus) + "종 " + fmt(d.units) + "개" : "재고 대조 중");
    display("supply", d.last_supply ? "마지막 입고 " + stamp(d.last_supply) : "24시간 동안 입고 없음");
    display("calc", "보관료 " + fmt(d.storage) + " · 폐기 원가 " + fmt(d.expired) + " · 원가 또는 매출 미확인 " + fmt(d.unknown) + "건");
    display("turns", "응대 " + fmt(d.turns) + "회 중 시간 초과 " + fmt(d.busy) + "회 · 중앙값 " + fmt(d.median_seconds) + "초 · 결제서 서명 " + fmt(d.signed) + "건 중 응답 첨부 " + fmt(d.delivered) + "건");
    const costly = (d.costly || []).map(x => x.name + " " + fmt(x.hourly)).join(" · ");
    display("carry", "비식품 예상 보관료 " + fmt(d.carry) + " / 시간" + (costly ? " · 상위 품목 " + costly : ""));
    display("journal", "사입 기록 사용량 " + fmt(d.journal_pct) + "% · " +
      (d.pending == null ? "사입 기록을 확인 중입니다." : "미확정 결제 " + fmt(d.pending) + "건"));
    const alerts = [];
    if (d.pending > 0) alerts.push("미확정 결제 " + d.pending + "건. 재시도 전에 원장을 확인하세요.");
    if (d.batch_errors >= 2) alerts.push("사입 검증 " + d.batch_errors + "회 연속 실패");
    if (d.journal_pct >= 80) alerts.push("사입 기록 사용량 " + fmt(d.journal_pct) + "%");
    if (!d.stock_current) alerts.push("재고 동기화 지연");
    if (d.private_unknown > 0) alerts.push("비공개 정산 " + d.private_unknown + "건 확인 중");
    if (d.network_waiting > 0) alerts.push("사입 영수증 " + fmt(d.network_waiting) + "건 추정치 반영");
    notice.dataset.urgent = alerts.length ? "yes" : "no";
    if (d.net < 0 && d.carry > 0) alerts.push("비식품 보관료가 시간당 약 " + fmt(d.carry) + "크레딧입니다. 고가 재고의 판매 조건을 확인하세요.");
    if (d.hour_busy >= 3) alerts.push("최근 1시간 응답 시간 초과 " + d.hour_busy + "회");
    notice.textContent = alerts.join(" · ");
    notice.hidden = !alerts.length;
  }
  let loading = false;
  async function load() {
    if (document.hidden || loading) return;
    loading = true;
    try {
      const res = await fetch("./owner-summary.json", {cache:"no-store",signal:AbortSignal.timeout(9000)});
      render(res.ok ? await res.json() : null);
    } catch (_) { render(null); } finally { loading = false; }
  }
  load();
  setInterval(load, 20000);
  document.addEventListener("visibilitychange", load);
})();

(() => {
  const stage = document.getElementById("visitorStage");
  const scene = document.querySelector(".scene");
  const countEl = document.getElementById("visitorCount");
  const pauseBtn = document.getElementById("toggleMotion");
  const simBtn = document.getElementById("simVisitor");
  if (!stage || !scene) return;

  const mgrBubble = document.getElementById("mgrBubble");
  const chatFeed = document.getElementById("chatFeed");
  const fmtTime = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
  const art = document.getElementById("shopperArt");
  const testBtn = document.getElementById("testVisitor");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  // The preview is a local story. Never infer a sale from an invoice, a name or a word match.
  const previews = [
    ["계란 20구 있나요?", "네, 20구 있어요!", "bag"],
    ["두유 한 팩 있나요?", "오늘은 다 팔렸어요.", "sad"],
    ["당근 두 개 주세요!", "여기 담아 드릴게요.", "bag"],
    ["우유는 어디 있나요?", "오른쪽 냉장고에 있어요.", ""],
    ["사과 있나요?", "네, 방금 들어왔어요!", "bag"],
    ["김치도 파시나요?", "내일 다시 들어와요.", "sad"]
  ];
  let previewIndex = 0;
  const pending = [];
  const seenLive = new Map();
  let current = null, paused = false, tick = null;

  function lookFor(name) {
    let h = 0;
    for (const c of name) h = (h * 31 + c.codePointAt(0)) >>> 0;
    return h % previews.length;
  }

  function say(node, title, text) {
    const label = document.createElement("b");
    label.textContent = title;
    const words = document.createElement("span");
    words.textContent = text;
    node.replaceChildren(label, words);
    node.hidden = false;
  }

  function updateCount() {
    if (!countEl) return;
    if (current?.kind === "preview") {
      countEl.textContent = "손님 체험 · 예시 대화 (실제 거래 없음)";
    } else if (current?.kind === "test") {
      countEl.textContent = "실제 문의 테스트 · " + (current.waiting ? "답변 대기 중" : "응대 결과");
    } else {
      countEl.textContent = current
        ? "최근 응대 재생 중" + (pending.length ? " · 다음 " + pending.length + "건" : "")
        : "새 손님을 기다리고 있어요";
    }
  }

  // One clock drives the two speakers. Pausing also freezes the pending scene transition.
  function armClock() {
    if (!tick || paused) return;
    const job = tick;
    job.start = performance.now();
    job.id = setTimeout(() => {
      if (job !== tick || paused) return;
      tick = null;
      job.run();
    }, job.ms);
  }

  function later(ms, run) {
    clearTimeout(tick?.id);
    tick = { ms, run };
    armClock();
  }

  function setPaused(value) {
    if (paused === value) return;
    paused = value;
    scene.classList.toggle("paused", value);
    if (pauseBtn) {
      pauseBtn.textContent = value ? "재생" : "일시정지";
      pauseBtn.setAttribute("aria-label", "애니메이션 " + pauseBtn.textContent);
    }
    if (value && tick) {
      clearTimeout(tick.id);
      tick.ms = Math.max(0, tick.ms - (performance.now() - tick.start));
    } else {
      armClock();
      if (!paused) nextVisit();
    }
  }
  pauseBtn?.addEventListener("click", () => setPaused(!paused));

  function nextVisit() {
    if (current || paused) return;
    while (pending.length && Date.now() / 1000 - pending[0].ts > 120) pending.shift();
    if (pending.length) playVisit(pending.shift());
    else updateCount();
  }

  function clearStage() {
    clearTimeout(tick?.id);
    tick = null;
    current = null;
    stage.replaceChildren();
    mgrBubble.hidden = true;
    mgrBubble.replaceChildren();
    delete scene.dataset.visit;
  }

  function playVisit(visit) {
    // An explicit tap takes priority. Resume interrupted inquiries after the preview.
    if (current?.kind === "live" && !current.answered) pending.unshift(current);
    clearStage();
    current = visit;
    visit.ready = false;
    const actor = document.createElement("div");
    actor.className = "visitor";
    actor.dataset.look = String(visit.look);
    const body = document.createElement("div");
    body.className = "vbody";
    body.append(art.content.cloneNode(true));
    const tag = document.createElement("div");
    tag.className = "vname";
    tag.textContent = visit.name;
    actor.append(body, tag);
    const bubble = document.createElement("div");
    bubble.className = "vbubble";
    bubble.hidden = true;
    stage.append(actor, bubble);
    scene.dataset.visit = "walk";
    updateCount();

    function leave() {
      bubble.hidden = true;
      mgrBubble.hidden = true;
      scene.dataset.visit = "leave";
      // A shopping bag is only part of the labelled, local preview.
      actor.dataset.mood = visit.mood || "";
      later(reduced.matches ? 1300 : 3000, () => {
        clearStage();
        nextVisit();
      });
    }

    function answer() {
      if (current !== visit || scene.dataset.visit !== "ask" || !visit.ready || visit.waiting) return;
      visit.answered = true;
      if (visit.failed) {
        say(bubble, visit.name, "응답을 받지 못했어요.");
        actor.dataset.mood = "sad";
      } else if (visit.reply) {
        say(mgrBubble, "매니저", visit.reply);
      }
      scene.dataset.visit = "reply";
      later(visit.kind === "preview" ? 4600 : 6300, leave);
    }
    visit.answer = answer;
    later(reduced.matches ? 240 : 2700, () => {
      scene.dataset.visit = "ask";
      say(bubble, visit.name, visit.question);
      later(2300, () => {
        visit.ready = true;
        if (visit.waiting) later(50000, leave);
        else answer();
      });
    });
  }

  simBtn?.addEventListener("click", () => {
    const look = previewIndex++ % previews.length;
    const [question, reply, mood] = previews[look];
    setPaused(false);
    playVisit({kind:"preview", name:"손님 · 체험", look, question, reply, mood});
  });

  function enqueueLive(visitors) {
    const now = Date.now() / 1000;
    for (const [key, ts] of seenLive) if (now - ts > 120) seenLive.delete(key);
    for (const v of visitors.slice(0, 4).reverse()) {
      if (!Number.isFinite(v.ts) || now - v.ts > 120 || v.ts > now + 5) continue;
      const name = String(v.name || "손님");
      const raw = String(v.reply || "");
      // Feed ids include a changing position in the log. Identify the actual event.
      const key = JSON.stringify([v.ts, name, v.item, raw]);
      if (seenLive.has(key)) continue;
      seenLive.set(key, v.ts);
      const pair = raw.match(/^\[문의\]\s*([\s\S]*?)\n\[답변\]\s*([\s\S]*)$/);
      const question = pair?.[1] || (v.stage === "aisle" && v.bubble) || (v.item || "상품") + " 문의";
      pending.push({kind:"live", ts:v.ts, name, look:lookFor(name), question,
        reply:pair ? pair[2] : raw, failed:v.failed === true});
    }
    // Only recent conversations animate. The history and KPI cards are independent.
    if (pending.length > 4) pending.splice(0, pending.length - 4);
    nextVisit();
    updateCount();
  }

  function renderChatFeed(list) {
    if (!chatFeed) return;
    if (!list || !list.length) {
      chatFeed.innerHTML = '<p class="note">최근 60분간 기록된 매니저 응대 대화가 없습니다.</p>';
      return;
    }
    const nodes = list.slice(0, 6).map(v => {
      const box = document.createElement("div");
      box.className = "chat-item";
      const meta = document.createElement("div");
      meta.className = "chat-meta";
      const left = document.createElement("span");
      const strong = document.createElement("strong");
      strong.textContent = `${v.name} · ${v.item || "🛒"}`;
      const tm = document.createTextNode(" · " + fmtTime.format((v.ts || 0) * 1000));
      left.append(strong, tm);
      const badge = document.createElement("span");
      badge.className = "chat-badge" + (v.failed ? " fail" : "");
      badge.textContent = v.failed ? "요청 종료" : "응대 기록";
      const rightWrap = document.createElement("span");
      rightWrap.className = "chat-badges";
      if (v.reply_label || typeof v.reply_sec === "number") {
        const lat = document.createElement("span");
        const sec = typeof v.reply_sec === "number" ? v.reply_sec : null;
        lat.className = "chat-lat" + (sec !== null && sec > 30 ? " slow" : sec !== null && sec <= 12 ? " fast" : "");
        lat.textContent = sec !== null ? `⏱️ ${sec}초` : `⚡ ${v.reply_label}`;
        rightWrap.append(lat);
      }
      rightWrap.append(badge);
      meta.append(left, rightWrap);

      const mgr = document.createElement("div");
      mgr.className = "chat-mgr";
      const av = document.createElement("img");
      av.src = "./manager.jpg";
      av.alt = "매니저";
      const txt = document.createElement("span");
      txt.textContent = v.failed ? "\uACE0\uAC1D\uC5D0\uAC8C \uC804\uB2EC\uB418\uC9C0 \uC54A\uC558\uC2B5\uB2C8\uB2E4." : v.reply || v.bubble || "";
      mgr.append(av, txt);

      box.append(meta, mgr);
      return box;
    });
    chatFeed.replaceChildren(...nodes);
  }


  const simPanel = document.getElementById("simTestPanel");
  const simForm = document.getElementById("simTestForm");
  const simInput = document.getElementById("simTestInput");
  const simResult = document.getElementById("simTestResult");
  let simBusy = false;

  async function runRealA2ATest(question) {
    if (simBusy || !question.trim()) return;
    simBusy = true;
    const chips = simPanel ? simPanel.querySelectorAll("button") : [];
    chips.forEach(b => { b.disabled = true; });
    if (simInput) simInput.disabled = true;

    const t0 = performance.now();
    const visit = {kind:"test", name:"손님 · 테스트", look:0, question, waiting:true};
    setPaused(false);
    playVisit(visit);
    // An answer may arrive before the walk ends or after another preview has started.
    function finishTest(reply, failed) {
      visit.waiting = false;
      visit.failed = failed;
      visit.reply = reply;
      if (current === visit) {
        visit.answer();
        updateCount();
      }
    }

    if (simResult) {
      simResult.hidden = false;
      simResult.innerHTML = `<div class="sim-meta"><span class="sim-badge">⏱️ 실제 A2A 응답 대기 중... <b id="simTick">0.0</b>초</span></div><div>질문: ${question.replace(/</g, "&lt;")}</div>`;
    }
    const tickEl = () => document.getElementById("simTick");
    const timer = setInterval(() => {
      const el = tickEl();
      if (el) el.textContent = ((performance.now() - t0) / 1000).toFixed(1);
    }, 100);

    try {
      const res = await fetch("/api/test-a2a", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: question, from: "손님-체험" })
      });
      const data = await res.json();
      clearInterval(timer);
      const sec = ((data.elapsed_ms || (performance.now() - t0)) / 1000).toFixed(2);
      if (!res.ok || !data.ok) {
        finishTest("", true);
        if (simResult) {
          simResult.innerHTML = `<div class="sim-meta"><span class="sim-badge err">⚠️ 실패 (${sec}초)</span></div><div>${String(data.error || "오류").replace(/</g, "&lt;")}</div>`;
        }
      } else {
        const pathBadge = data.fast_path
          ? `<span class="sim-badge fast">⚡ ${sec}초 · sales_handler 자동응답</span>`
          : `<span class="sim-badge llm">🤖 ${sec}초 · 매니저 LLM 응대</span>`;
        const jwtBadge = data.has_checkout_jwt
          ? `<span class="sim-badge jwt">🧾 결제서(checkout_jwt) 발급됨</span>`
          : `<span class="sim-badge">💬 일반 안내 (${data.state || "응답 완료"})</span>`;
        const replySafe = String(data.reply || "(빈 응답)").replace(/</g, "&lt;");
        if (simResult) {
          simResult.innerHTML = `<div class="sim-meta">${pathBadge}${jwtBadge}</div><div>${replySafe}</div>`;
        }
        finishTest(data.reply || "", !data.reply);
      }
    } catch (err) {
      finishTest("", true);
      clearInterval(timer);
      const sec = ((performance.now() - t0) / 1000).toFixed(2);
      if (simResult) {
        simResult.innerHTML = `<div class="sim-meta"><span class="sim-badge err">⚠️ 네트워크 오류 (${sec}초)</span></div><div>${String(err).replace(/</g, "&lt;")}</div>`;
      }
    } finally {
      simBusy = false;
      chips.forEach(b => { b.disabled = false; });
      if (simInput) simInput.disabled = false;
    }
  }

  if (testBtn && simPanel) {
    testBtn.addEventListener("click", () => {
      simPanel.hidden = !simPanel.hidden;
      testBtn.setAttribute("aria-expanded", String(!simPanel.hidden));
      testBtn.textContent = simPanel.hidden ? "실제 문의 테스트" : "테스트 패널 닫기";
    });
    simPanel.querySelectorAll(".sim-chip").forEach(chip => {
      chip.addEventListener("click", () => runRealA2ATest(chip.dataset.q || ""));
    });
    simForm?.addEventListener("submit", e => {
      e.preventDefault();
      runRealA2ATest(simInput.value.trim());
    });
  }
  async function pollVisitors() {
    if (document.hidden) return;
    try {
      const res = await fetch("./visitors.json", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      const mEl = document.getElementById("stat_margin");
      const unknownEl = document.getElementById("stat_margin_unknown");
      const estimated = data.settled_margin_basis === "actual_with_estimated_links";
      const actual = data.settled_margin_basis === "actual" || estimated;
      const linked = Number.isInteger(data.settled_linked_estimated_60m) ? data.settled_linked_estimated_60m : 0;
      const unknown = actual && Number.isInteger(data.settled_cost_unknown_60m) ? data.settled_cost_unknown_60m : 0;
      if (mEl) {
        const v = data.settled_margin_60m;
        const allUnknown = unknown > 0 && unknown === data.settled_count_60m;
        mEl.textContent = !actual || !Number.isFinite(v) || allUnknown ? "—"
          : (estimated ? "약 " : "") + (v < 0 ? "−" : v > 0 ? "+" : "") + Math.abs(v).toLocaleString("ko-KR") + "원";
        mEl.title = linked ? "봉인 정산 추정 연결: 결제서 발급 시각·재고 소멸과 실물 원가를 대조했습니다. 수수료는 판매가의 1%(버림) + 210원이며 실제 입금액은 미확인입니다." : "";
      }
      if (unknownEl) {
        unknownEl.hidden = unknown === 0 && linked === 0;
        unknownEl.textContent = [
          linked ? `· 추정 연결 ${linked.toLocaleString("ko-KR")}건` : "",
          unknown ? `· 원가·순마진 미확인 ${unknown.toLocaleString("ko-KR")}건` : "",
        ].filter(Boolean).join(" ");
      }
      const mfBar = document.getElementById("missedFoodBar");
      const mgNote = document.getElementById("missedGoodsNote");
      const mmNote = document.getElementById("missedMarketNote");
      if (mfBar) {
        let demand;
        try {
          const res = await fetch("./missed-demand.json", { cache: "no-store" });
          if (res.ok) demand = await res.json();
        } catch (e) {}
        const fresh = demand && demand.schema === 1 &&
          Date.now() / 1000 - demand.generated_at <= 180;
        const count = n => Number(n || 0).toLocaleString("ko-KR") + "명";
        if (!fresh) {
          mfBar.textContent = "최근 24시간 집계 갱신을 확인하지 못했습니다.";
          if (mgNote) mgNote.textContent = "";
          if (mmNote) mmNote.textContent = "";
        } else {
          const food = Array.isArray(demand.foods) ? demand.foods : [];
          const goods = Array.isArray(demand.goods) ? demand.goods : [];
          const stocked = food.filter(r => r.sold_out || r.not_stocked || r.condition_unmet);
          const prevDet = mfBar.querySelector("details.missed-all");
          const wasOpen = Boolean(prevDet && prevDet.open);
          const mkBadge = (txt, bg, fg, bd) => {
            const s = document.createElement("span");
            s.textContent = txt;
            s.style.cssText = `display:inline-flex;align-items:center;padding:4px 10px;border-radius:999px;font-size:12.5px;font-weight:700;background:${bg};color:${fg};border:1px solid ${bd}`;
            return s;
          };
          const chips = stocked.map(r => {
            const s = document.createElement("span");
            s.className = "mchip";
            const splits = [
              r.sold_out ? `품절 ${count(r.sold_out)}` : "",
              r.not_stocked ? `미보유 ${count(r.not_stocked)}` : "",
              r.condition_unmet ? `조건 미충족 ${count(r.condition_unmet)}` : "",
            ].filter(Boolean);
            s.textContent = `${r.item} ${count(r.count - r.market_unhandled)} · ${splits.join(" / ")}`;
            return s;
          });
          if (chips.length) {
            const wrap = document.createElement("div");
            wrap.style.cssText = "display:flex;flex-direction:column;gap:8px;width:100%";

            const topRow = document.createElement("div");
            topRow.style.cssText = "display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px";
            const missTop = [...stocked]
              .map(r => ({ item: r.item, n: (r.sold_out || 0) + (r.not_stocked || 0) }))
              .filter(x => x.n > 0)
              .sort((a, b) => b.n - a.n)
              .slice(0, 3);
            const unmetTop = [...stocked]
              .map(r => ({ item: r.item, n: r.condition_unmet || 0, miss: (r.sold_out || 0) + (r.not_stocked || 0) }))
              .filter(x => x.n >= 3 && x.n > x.miss)
              .sort((a, b) => b.n - a.n)
              .slice(0, 3);
            if (missTop.length) {
              const lbl = document.createElement("span");
              lbl.textContent = "🟢 사입 검토 TOP";
              lbl.style.cssText = "font-size:12px;font-weight:800;color:#166534;margin-right:2px";
              topRow.appendChild(lbl);
              missTop.forEach(x => topRow.appendChild(mkBadge(`${x.item} ${count(x.n)}`, "#ecfdf5", "#166534", "#86efac")));
            }
            if (unmetTop.length) {
              const lbl2 = document.createElement("span");
              lbl2.textContent = "🟠 규격 미충족(헛사입 주의)";
              lbl2.style.cssText = "font-size:12px;font-weight:800;color:#9a3412;margin-left:6px;margin-right:2px";
              topRow.appendChild(lbl2);
              unmetTop.forEach(x => topRow.appendChild(mkBadge(`${x.item} ${count(x.n)}`, "#fff7ed", "#9a3412", "#fdba74")));
            }
            wrap.appendChild(topRow);

            const det = document.createElement("details");
            det.className = "missed-all";
            det.open = wasOpen;
            det.style.cssText = "width:100%";
            const sum = document.createElement("summary");
            sum.textContent = `전체 ${stocked.length}개 식품 품목 상세 보기`;
            sum.style.cssText = "cursor:pointer;font-size:12px;font-weight:700;color:#475569;user-select:none;padding:2px 0";
            det.appendChild(sum);
            const inner = document.createElement("div");
            inner.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;margin-top:8px";
            inner.append(...chips);
            det.appendChild(inner);
            wrap.appendChild(det);

            mfBar.replaceChildren(wrap);
          } else {
            mfBar.textContent = "최근 24시간 확인된 미충족 식품 문의가 없습니다.";
          }
          const outside = [...food, ...goods].filter(r => r.market_unhandled);
          if (mmNote) mmNote.textContent = outside.length
            ? "장터 미취급: " + outside.map(r => `${r.item} ${count(r.market_unhandled)}`).join(" · ") : "";
          const nongoods = goods.filter(r => r.count > r.market_unhandled);
          if (mgNote) mgNote.textContent = nongoods.length
            ? "비식품 (사입 참고 제외): " + nongoods.map(r => `${r.item} ${count(r.count - r.market_unhandled)}`).join(" · ") : "";
        }
      }
      // The old "register" and "settled" labels can be word matches.
      const recent = Array.isArray(data.visitors) ? data.visitors : [];
      renderChatFeed(recent);
      enqueueLive(recent);
    } catch (e) {}
  }

  updateCount();

  // Desktop split-pane for clicking staff cards (>= 840px opens beside store view)
  const ws = document.getElementById("workspace");
  const pane = document.getElementById("staffPane");
  const frame = document.getElementById("staffFrame");
  const sideImg = document.getElementById("sideImg");
  const sideTitle = document.getElementById("sideTitle");
  const sideSub = document.getElementById("sideSub");
  const sidePopout = document.getElementById("sidePopout");
  const sideClose = document.getElementById("sideClose");
  const staffCards = Array.from(document.querySelectorAll(".staff-card:not([data-full-page])"));
  const desktopMQ = window.matchMedia("(min-width: 840px)");
  let activeCard = null;

  function closePane() {
    if (!ws || !pane) return;
    ws.classList.remove("pane-open");
    pane.hidden = true;
    staffCards.forEach(c => c.classList.remove("active"));
    activeCard = null;
  }

  function openPane(card) {
    if (!ws || !pane || !frame) return;
    if (activeCard === card && !pane.hidden) { closePane(); return; }
    const url = card.getAttribute("href");
    if (sideTitle) sideTitle.textContent = card.dataset.title || "직원";
    if (sideSub) sideSub.textContent = card.dataset.sub || "";
    if (sideImg && card.dataset.img) sideImg.src = card.dataset.img;
    if (sidePopout) sidePopout.href = url;
    if (frame.getAttribute("src") !== url) frame.setAttribute("src", url);
    pane.hidden = false;
    ws.classList.add("pane-open");
    staffCards.forEach(c => c.classList.toggle("active", c === card));
    activeCard = card;
  }

  staffCards.forEach(card => {
    card.addEventListener("click", e => {
      if (!desktopMQ.matches) return; // Mobile keeps normal link navigation
      e.preventDefault();
      openPane(card);
    });
  });
  if (sideClose) sideClose.addEventListener("click", closePane);
  document.addEventListener("keydown", e => { if (e.key === "Escape" && activeCard) closePane(); });


  // Real-time village time-of-day & weather atmosphere from /live_market.json
  const vhud = document.getElementById("villageHud");
  const weatherFx = document.getElementById("weatherFx");
  let lastFxKey = "";

  function classifyTime(part) {
    const s = String(part || "");
    if (s.includes("밤") || s.includes("새벽")) return "night";
    if (s.includes("저녁") || s.includes("해질")) return "evening";
    if (s.includes("아침")) return "morning";
    return "day";
  }
  function classifyWeather(w) {
    const s = String(w || "");
    if (s.includes("비") || s.includes("소나기")) return "rain";
    if (s.includes("눈")) return "snow";
    if (s.includes("바람")) return "wind";
    if (s.includes("흐림") || s.includes("구름")) return "cloudy";
    return "sunny";
  }
  function weatherIcon(wType, tType) {
    if (wType === "rain") return "🌧️";
    if (wType === "snow") return "❄️";
    if (wType === "wind") return "💨";
    if (wType === "cloudy") return "☁️";
    return tType === "night" ? "🌙" : tType === "evening" ? "🌇" : "☀️";
  }
  function buildWeatherFx(wType, tType) {
    if (!weatherFx) return;
    const key = wType + "|" + tType;
    if (key === lastFxKey) return;
    lastFxKey = key;
    weatherFx.replaceChildren();
    const frag = document.createDocumentFragment();
    if (wType === "rain") {
      for (let i = 0; i < 28; i++) {
        const d = document.createElement("span");
        d.className = "drop";
        d.style.left = ((i * 3.7 + (i % 3) * 1.1) % 104) + "%";
        d.style.setProperty("--dur", (0.75 + (i % 5) * 0.14).toFixed(2) + "s");
        d.style.setProperty("--del", (-((i * 0.19) % 1.4)).toFixed(2) + "s");
        frag.appendChild(d);
      }
    } else if (wType === "snow") {
      for (let i = 0; i < 22; i++) {
        const f = document.createElement("span");
        f.className = "flake";
        f.style.left = ((i * 4.6) % 100) + "%";
        f.style.setProperty("--dur", (3.8 + (i % 5) * 0.65).toFixed(2) + "s");
        f.style.setProperty("--del", (-((i * 0.41) % 4.5)).toFixed(2) + "s");
        frag.appendChild(f);
      }
    } else if (wType === "wind") {
      for (let i = 0; i < 10; i++) {
        const g = document.createElement("span");
        g.className = "gust";
        g.style.top = (12 + i * 8) + "%";
        g.style.setProperty("--dur", (1.9 + (i % 4) * 0.45).toFixed(2) + "s");
        g.style.setProperty("--del", (-((i * 0.37) % 2.4)).toFixed(2) + "s");
        frag.appendChild(g);
      }
    }
    if (tType === "night") {
      const spots = [[8,18],[15,12],[84,14],[91,22],[78,8],[93,34],[6,32]];
      spots.forEach(([x, y], i) => {
        const st = document.createElement("span");
        st.className = "star";
        st.style.left = x + "%";
        st.style.top = y + "%";
        st.style.setProperty("--del", (i * 0.45) + "s");
        frag.appendChild(st);
      });
    }
    weatherFx.appendChild(frag);
  }

  async function pollVillageAtmosphere() {
    if (document.hidden) return;
    try {
      const res = await fetch("/live_market.json", { cache: "no-store" });
      if (!res.ok) return;
      const m = await res.json();
      const v = m.village || {};
      const tType = classifyTime(v.part);
      const wType = classifyWeather(v.weather);
      scene.dataset.time = tType;
      scene.dataset.weather = wType;
      buildWeatherFx(wType, tType);

      if (vhud) {
        const icon = weatherIcon(wType, tType);
        const mainTxt = [v.weekday, v.part, v.weather].filter(Boolean).join(" · ");
        const pills = [];
        const p1 = document.createElement("span");
        p1.className = "vhud-pill";
        p1.textContent = `${icon} ${mainTxt || "마을 연결 중"}`;
        pills.push(p1);
        if (v.market_day) {
          const pm = document.createElement("span");
          pm.className = "vhud-pill event";
          pm.textContent = "🛍️ 장날";
          pills.push(pm);
        }
        if (v.payday) {
          const pp = document.createElement("span");
          pp.className = "vhud-pill payday";
          pp.textContent = "💰 월급날";
          pills.push(pp);
        }
        if (typeof v.wanting_to_come === "number") {
          const pc = document.createElement("span");
          pc.className = "vhud-pill crowd";
          pc.textContent = `👥 \uC7A5\uD130\uC5D0 \uB098\uC624\uACE0 \uC2F6\uC740 \uAC00\uAD6C ${v.wanting_to_come}가구`;
          pills.push(pc);
        }
        vhud.replaceChildren(...pills);
      }
    } catch (e) {}
  }
  pollVillageAtmosphere();
  setInterval(pollVillageAtmosphere, 5000);

  pollVisitors();
  setInterval(pollVisitors, 3000);

  window.addEventListener("message", (e) => {
    if (e.origin !== location.origin || !e.data || e.data.type !== "staff-pane-title") return;
    const t = document.getElementById("sideTitle");
    const s = document.getElementById("sideSub");
    const im = document.getElementById("sideImg");
    const ex = document.getElementById("sidePopout");
    if (t && e.data.title) t.textContent = e.data.title;
    if (s && e.data.sub) s.textContent = e.data.sub;
    if (im && e.data.img) im.src = e.data.img;
    if (ex && e.data.href) ex.href = e.data.href;
  });

})();

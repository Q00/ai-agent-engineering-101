"use strict";
// Live overview: the one screen to read in five seconds, the same on desktop and on the iPhone home-screen app.
// Reads dashboard.json (written every minute) and animates between updates; respects prefers-reduced-motion.

(() => {
  const $ = (id) => document.getElementById(id);
  const nf = new Intl.NumberFormat("ko-KR");
  const fmt = (n) => (typeof n === "number" && Number.isFinite(n) ? nf.format(Math.round(n)) : "—");
  const compact = (n) => (typeof n !== "number" ? "—" : Math.abs(n) >= 1e6 ? `${(n / 1e6).toFixed(2)}M`
    : Math.abs(n) >= 1e3 ? `${Math.round(n / 1e3)}K` : String(Math.round(n)));
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; };
  let live = null, observed = 0, seen = new Set();

  // ---------- headline ----------
  function delta(node, now, before, { invert = false, unit = "" } = {}) {
    if (typeof now !== "number" || typeof before !== "number" || now === before) { node.textContent = "24h 변화 없음"; node.className = "lv-delta"; return; }
    const better = invert ? now < before : now > before;
    const diff = invert ? before - now : now - before;
    node.textContent = `${better ? "▲" : "▼"} ${unit === "rank" ? Math.abs(diff) + "계단" : compact(Math.abs(diff))} · 24h`;
    node.className = `lv-delta ${better ? "up" : "down"}`;
  }

  function headline(h) {
    $("lv-rank").textContent = h.rank ? `${h.rank}위` : "—";
    delta($("lv-rank-d"), h.rank, h.rank_24h, { invert: true, unit: "rank" });
    $("lv-cash").textContent = compact(h.cash);
    delta($("lv-cash-d"), h.cash, h.cash_24h);
    $("lv-sales").textContent = `${fmt(h.sales_24h)}건`;
    $("lv-sales-d").textContent = `매출 ${compact(h.revenue_24h)} credits`;
    $("lv-conv").textContent = typeof h.conversion === "number" ? `${Math.round(h.conversion * 100)}%` : "—";
    $("lv-conv-d").textContent = "결제서 받은 손님 중 구매";
  }

  // ---------- context + countdown + attention ----------
  function context(d) {
    const v = d.village || {};
    $("lv-village").textContent = [v.weekday, v.part, v.weather, v.payday ? "급여일" : "", v.market_day ? "장날" : ""].filter(Boolean).join(" · ");
    const box = $("lv-attention");
    box.replaceChildren(...(d.attention || []).map((a) => {
      const b = el("button", a.text, `lv-pill ${a.kind}`);
      b.type = "button";
      b.addEventListener("click", () => document.querySelector(`.tabs [data-tab="${a.tab}"]`)?.click());
      return b;
    }));
    box.hidden = !(d.attention || []).length;
  }

  function countdown() {
    const r = live?.restock;
    const node = $("lv-restock");
    if (!r || typeof r.opens_at !== "number") { node.textContent = "입고 창 정보 없음"; return; }
    const now = Date.now() / 1000;
    let label, left, total = 180;
    if (now < r.opens_at) { left = r.opens_at - now; label = "다음 입고 창"; total = Math.max(left, 60); }
    else if (now < r.closes_at) { left = r.closes_at - now; label = "입고 창 열림 · 남은 시간"; }
    else { left = 0; label = "입고 창 갱신 대기"; }
    const m = Math.floor(left / 60), s = Math.floor(left % 60);
    node.textContent = `${label} ${m}:${String(s).padStart(2, "0")}`;
    node.classList.toggle("open", now >= r.opens_at && now < r.closes_at);
  }

  // ---------- funnel with live particles ----------
  const STAGES = [["households", "마을 가구"], ["in_town", "장에 나온 집"], ["talked", "우리와 대화"],
    ["checkout", "결제서 받음"], ["paid", "구매"], ["repeat", "재방문"]];
  let funnel = null, particles = [], rafId = 0;

  function drawFunnel(flow) {
    const svg = $("lv-funnel");
    const W = 600, rowH = 46, top = 12, H = top + STAGES.length * rowH;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const vals = STAGES.map(([k]) => Math.max(0, flow[k] || 0));
    const max = Math.max(1, vals[0]);
    const cx = 290, maxW = 300;                       // room on the left for the stage names
    // square-root widths keep 2 and 500 both readable; the numbers carry the exact values
    const width = (v) => Math.max(10, Math.sqrt(v / max) * maxW);
    const rows = vals.map((v, i) => ({ v, w: width(v), y: top + i * rowH }));
    let html = "";
    rows.forEach((r, i) => {
      if (i < rows.length - 1) {
        const n = rows[i + 1];
        html += `<path class="lv-link" d="M${cx - r.w / 2},${r.y + 22} L${cx + r.w / 2},${r.y + 22} L${cx + n.w / 2},${n.y} L${cx - n.w / 2},${n.y} Z"/>`;
      }
      html += `<rect class="lv-stage" x="${cx - r.w / 2}" y="${r.y}" width="${r.w}" height="22" rx="4"><title>${STAGES[i][1]}: ${fmt(r.v)}</title></rect>`;
      html += `<text class="lv-stage-label" x="${cx - maxW / 2 - 8}" y="${r.y + 15}" text-anchor="end">${STAGES[i][1]}</text>`;
      html += `<text class="lv-stage-value" x="${cx + maxW / 2 + 10}" y="${r.y + 15}">${fmt(r.v)}</text>`;
      if (i > 0 && rows[i - 1].v) {
        html += `<text class="lv-stage-rate" x="${cx + maxW / 2 + 60}" y="${r.y + 15}">${Math.round((r.v / rows[i - 1].v) * 100)}%</text>`;
      }
    });
    html += `<g id="lv-dots"></g>`;
    svg.innerHTML = html;
    funnel = { rows, cx, vals };
  }

  function spawn() {
    if (!funnel) return;
    // particles start in the stage they are in now and fall through each step with the real conversion rate
    const r0 = funnel.rows[1];
    particles.push({ stage: 1, x: funnel.cx + (Math.random() - 0.5) * r0.w * 0.8, y: r0.y + 11, vy: 0.45 + Math.random() * 0.25, out: 0 });
    if (particles.length > 80) particles.shift();
  }

  function tick() {
    rafId = requestAnimationFrame(tick);              // keep the loop alive even before the first data arrives
    const g = document.getElementById("lv-dots");
    if (!funnel || !g || document.hidden) return;
    const rows = funnel.rows;
    for (const p of particles) {
      if (p.out) { p.x += p.out; p.alpha = (p.alpha ?? 1) - 0.02; continue; }
      p.y += p.vy;
      const next = rows[p.stage + 1];
      if (next && p.y >= next.y) {
        const rate = funnel.vals[p.stage] ? funnel.vals[p.stage + 1] / funnel.vals[p.stage] : 0;
        if (Math.random() < rate) { p.stage += 1; p.x = funnel.cx + (p.x - funnel.cx) * (next.w / rows[p.stage - 1].w); }
        else { p.out = (p.x < funnel.cx ? -1 : 1) * 1.6; }
      }
      if (!next && p.y > rows[rows.length - 1].y + 20) p.alpha = 0;
    }
    particles = particles.filter((p) => (p.alpha ?? 1) > 0);
    g.innerHTML = particles.map((p) => `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="2.6" class="lv-dot${p.out ? " gone" : ""}" opacity="${(p.alpha ?? 1).toFixed(2)}"/>`).join("");
  }

  // ---------- conversation feed ----------
  const OUTCOME = { paid: ["✓ 구매", "good"], checkout: ["결제서 받음", "accent"], soldout: ["! 품절", "warn"],
    hold: ["보류 요청", "muted"], answered: ["답변", "muted"] };
  function ago(ts) {
    const s = Math.max(0, Date.now() / 1000 - ts);
    return s < 60 ? "방금" : s < 3600 ? `${Math.floor(s / 60)}분 전` : `${Math.floor(s / 3600)}시간 전`;
  }
  function feed(list) {
    const box = $("lv-feed");
    const items = (list || []).slice(0, matchMedia("(max-width: 760px)").matches ? 5 : 8);
    if (!items.length) { box.replaceChildren(el("p", "아직 대화가 없습니다.", "muted")); return; }
    box.replaceChildren(...items.map((c) => {
      const key = `${c.who}:${c.ts}`;
      const card = el("article", null, `lv-chat${seen.has(key) ? "" : " fresh"}`);
      seen.add(key);
      const head = el("header");
      const avatar = el("span", (c.who || "?").slice(0, 1), "lv-avatar");
      const who = el("div");
      who.append(el("b", (c.who || "").replace(/-[0-9a-f]{4}$/, "")),
        el("small", [c.area, c.segment, ago(c.ts)].filter(Boolean).join(" · ")));
      const [label, tone] = OUTCOME[c.outcome] || [c.outcome, "muted"];
      head.append(avatar, who, el("span", label, `lv-outcome ${tone}`));
      const ask = el("p", null, "lv-bubble them");
      ask.append(el("span", c.ask));
      const reply = el("p", null, "lv-bubble us");
      reply.append(el("span", c.reply));
      card.append(head, ask, reply);
      if (Date.now() / 1000 - c.ts < 120) card.append(el("span", "", "lv-typing"));
      return card;
    }));
  }

  // ---------- pulse (our sales per 10 min) ----------
  function pulse(p) {
    const svg = $("lv-pulse");
    const W = 560, H = 120, pad = 22;
    const ours = p.ours || [], market = p.market || [];
    const max = Math.max(1, ...ours);
    const bw = (W - pad) / Math.max(1, ours.length);
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    let html = `<line class="lv-base" x1="${pad}" x2="${W}" y1="${H - 18}" y2="${H - 18}"/>`;
    ours.forEach((v, i) => {
      const h = v ? Math.max(4, (v / max) * (H - 34)) : 2;
      const x = pad + i * bw + 3, y = H - 18 - h;
      const t0 = new Date((p.start + i * p.bucket) * 1000), t1 = new Date((p.start + (i + 1) * p.bucket) * 1000);
      const share = market[i] ? ((v / market[i]) * 100).toFixed(1) : "0.0";
      const hm = (d) => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
      html += `<rect class="lv-bar${v ? "" : " zero"}" x="${x}" y="${y}" width="${bw - 6}" height="${h}" rx="3"><title>${hm(t0)}–${hm(t1)} · 우리 ${v}건 · 시장 ${market[i] || 0}건 (점유 ${share}%)</title></rect>`;
    });
    html += `<text class="lv-axis" x="${pad}" y="${H - 4}">2시간 전</text><text class="lv-axis" x="${W - 26}" y="${H - 4}">지금</text>`;
    html += `<text class="lv-axis" x="0" y="${H - 18 - (H - 34) + 4}">${max}</text>`;
    svg.innerHTML = html;
    const total = ours.reduce((a, b) => a + b, 0), mk = market.reduce((a, b) => a + b, 0);
    $("lv-pulse-sum").textContent = `최근 2시간 우리 ${total}건 · 시장 ${fmt(mk)}건 · 점유 ${mk ? ((total / mk) * 100).toFixed(2) : "0"}%`;
  }

  // ---------- village needs ----------
  function needs(n) {
    const rows = Object.entries(n || {});
    const max = Math.max(0.0001, ...rows.map(([, v]) => v));
    $("lv-needs").replaceChildren(...rows.map(([k, v]) => {
      const li = el("li");
      const bar = el("span", null, "lv-need-bar");
      const fill = el("i");
      fill.style.width = `${Math.round((v / max) * 100)}%`;
      bar.append(fill);
      li.append(el("span", k), bar, el("b", `${Math.round(v * 100)}%`));
      return li;
    }));
  }

  // ---------- load ----------
  async function load() {
    try {
      const r = await fetch("/dashboard.json", { cache: "no-store" });
      if (!r.ok) return;
      const d = await r.json();
      if (!d.live || d.live.error) return;
      live = d.live;
      if (d.observed_at !== observed) {
        observed = d.observed_at;
        headline(live.headline || {});
        context(live);
        drawFunnel(live.flow || {});
        feed(live.conversations);
        pulse(live.pulse || {});
        needs(live.needs);
        const age = Math.round(Date.now() / 1000 - d.observed_at);
        $("lv-fresh").textContent = age < 120 ? "LIVE" : `${Math.round(age / 60)}분 전 데이터`;
        $("lv-fresh").classList.toggle("stale", age >= 120);
      }
    } catch { /* keep the last good frame */ }
  }

  load();
  setInterval(load, 15000);
  setInterval(countdown, 1000);
  setInterval(() => live && feed(live.conversations), 30000);
  if (!reduced) {
    // spawn in proportion to how busy the village is right now (households in town)
    setInterval(() => { const busy = (live?.flow?.in_town || 50) / 100; if (Math.random() < 0.6 * busy) spawn(); }, 220);
    rafId = requestAnimationFrame(tick);
  }
})();

"use strict";

const $ = (id) => document.getElementById(id);
const operator = "운영자";
const nf = new Intl.NumberFormat("ko-KR");
const fmt = (n) => (typeof n === "number" && Number.isFinite(n) ? nf.format(Math.round(n)) : "—");
const signed = (n) => (typeof n === "number" ? (n > 0 ? "+" : "") + fmt(n) : "—");
const pct = (n, d = 0) => (typeof n === "number" && Number.isFinite(n) ? `${(n * 100).toFixed(d)}%` : "—");
const time = (ts) => (ts ? new Date(ts * 1000).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" }) : "");
const signatures = new Map();
let dash = null;
let lastStateAt = 0;
let sending = false;

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function once(key, value, render) {
  const sig = JSON.stringify(value);
  if (signatures.get(key) === sig) return;
  signatures.set(key, sig);
  render();
}

function setText(id, text) { const n = $(id); if (n) n.textContent = text; }

function fillTable(id, rows, cols, empty, isMe) {
  const body = $(id);
  once(id, rows, () => {
    if (!rows.length) {
      const tr = el("tr");
      const td = el("td", empty, "muted");
      td.colSpan = cols.length;
      tr.append(td);
      body.replaceChildren(tr);
      return;
    }
    body.replaceChildren(...rows.map((r) => {
      const tr = el("tr", null, isMe && isMe(r) ? "me" : "");
      for (const [get, cls] of cols) tr.append(el("td", get(r), cls || ""));
      return tr;
    }));
  });
}

// --- tabs and theme

const tabs = [...document.querySelectorAll(".tabs button")];
function show(name) {
  for (const b of tabs) b.setAttribute("aria-selected", String(b.dataset.tab === name));
  for (const v of document.querySelectorAll(".view")) v.hidden = v.id !== `view-${name}`;
  try { localStorage.setItem("tab", name); } catch {}
  if (name === "agent") $("chat").scrollTop = $("chat").scrollHeight;
}
tabs.forEach((b) => b.addEventListener("click", () => show(b.dataset.tab)));
{
  const wanted = new URLSearchParams(location.search).get("tab");
  let saved = null;
  try { saved = localStorage.getItem("tab"); } catch {}
  const known = (t) => tabs.some((b) => b.dataset.tab === t);
  show(known(wanted) ? wanted : known(saved) ? saved : "live");
}

function applyTheme(t) { if (t) document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme; }
try { applyTheme(localStorage.getItem("theme")); } catch {}
$("theme").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme === "dark"
    || (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
  const next = dark ? "light" : "dark";
  applyTheme(next);
  try { localStorage.setItem("theme", next); } catch {}
});

// --- charts (inline SVG)

function lineChart(id, points, { invert = false, label = fmt } = {}) {
  const box = $(id);
  once(id, points, () => {
    if (points.length < 2) { box.replaceChildren(el("p", "기록이 쌓이면 그래프가 나타납니다.", "muted small")); return; }
    const W = 600, H = 160, P = 28;
    const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs);
    let y0 = Math.min(...ys), y1 = Math.max(...ys);
    if (y0 === y1) { y0 -= 1; y1 += 1; }
    const sx = (x) => P + ((x - x0) / (x1 - x0 || 1)) * (W - P * 1.5);
    const sy = (y) => (invert ? 8 + ((y - y0) / (y1 - y0)) * (H - 30) : H - 22 - ((y - y0) / (y1 - y0)) * (H - 30));
    const d = points.map((p, i) => `${i ? "L" : "M"}${sx(p[0]).toFixed(1)},${sy(p[1]).toFixed(1)}`).join("");
    const base = H - 22;
    const area = invert ? "" : `${d}L${sx(x1).toFixed(1)},${base}L${sx(x0).toFixed(1)},${base}Z`;
    const ticks = [y0, (y0 + y1) / 2, y1];
    const svg = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img">
      ${ticks.map((t) => `<line class="grid-line" x1="${P}" x2="${W}" y1="${sy(t)}" y2="${sy(t)}"/>
        <text class="axis" x="0" y="${sy(t) + 3}">${label(t)}</text>`).join("")}
      <path class="area" d="${area}"/><path class="line" d="${d}"/>
      <text class="axis" x="${P}" y="${H - 4}">${time(x0)}</text>
      <text class="axis" x="${W - 40}" y="${H - 4}">${time(x1)}</text></svg>`;
    box.innerHTML = svg;
  });
}

function barChart(id, values) {
  const box = $(id);
  once(id, values, () => {
    const W = 600, H = 140, max = Math.max(1, ...values), w = W / values.length;
    const bars = values.map((v, i) => {
      const h = v ? Math.max(3, (v / max) * (H - 24)) : 2;
      return `<rect class="bar${v ? "" : " zero"}" x="${i * w + 2}" y="${H - 18 - h}" width="${w - 4}" height="${h}" rx="2"><title>${values.length - i}시간 전: ${v}건</title></rect>`;
    }).join("");
    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img">${bars}
      <text class="axis" x="0" y="${H - 4}">24시간 전</text><text class="axis" x="${W - 30}" y="${H - 4}">지금</text></svg>`;
  });
}

// --- KPIs shared by the overview and the strategy tab

function kpiValues(d) {
  const f = d.funnel || {}, s = d.sales || {}, me = d.me || {};
  return {
    quoted_ratio: f.talks_24h ? f.quoted_24h / f.talks_24h : null,
    median_price_ratio: s.median_price_ratio,
    settles_24h: me.settles_24h,
    repeat: me.repeat,
    expired_share: s.spend_total ? s.expired_cost / s.spend_total : null,
  };
}

function kpiState(p, value) {
  if (typeof value !== "number") return { cls: "", progress: 0, text: "데이터 없음" };
  const ok = p.lower_is_better ? value <= p.target : value >= p.target;
  const ratioKinds = ["quoted_ratio", "median_price_ratio", "expired_share"];
  const show = (v) => (ratioKinds.includes(p.kpi) ? (p.kpi === "median_price_ratio" ? v.toFixed(2) : pct(v)) : fmt(v));
  const progress = p.lower_is_better ? Math.min(1, value ? p.target / value : 1) : Math.min(1, value / p.target);
  return { cls: ok ? "ok" : "miss", progress, text: `${show(value)} / 목표 ${p.lower_is_better ? "≤" : "≥"} ${show(p.target)}` };
}

// --- render the dashboard file

function render(d) {
  dash = d;
  const me = d.me || {}, s = d.sales || {}, w = d.wallets || {}, st = d.strategy || {};
  setText("updated", `데이터 ${new Date(d.observed_at * 1000).toLocaleString("ko-KR")}`);
  const stale = Date.now() / 1000 - d.observed_at > 300;
  if (stale) setText("updated", `데이터 지연 · ${time(d.observed_at)} (dashboard_watch.py 확인)`);

  // overview
  setText("k-rank", me.rank ? `${me.rank}위` : "—");
  setText("k-rank-sub", me.shops_ranked ? `${me.shops_ranked}개 가게 중` : "");
  setText("k-cash", signed(me.cash));
  setText("k-cash-sub", `장부가 ${signed(me.book)}`);
  setText("k-settles", fmt(me.settles));
  setText("k-settles-sub", `최근 24시간 ${fmt(me.settles_24h)}건`);
  setText("k-model", typeof me.model === "number" ? me.model.toFixed(3) : "—");
  setText("k-model-sub", me.model_rank ? `추정 ${me.model_rank}위 · 현금 73% + 정산 22% + 재구매 5%` : "");
  const alive = $("ov-alive");
  alive.textContent = me.alive ? "시장 접속 중" : "시장 연결 끊김";
  alive.className = "chip" + (me.alive ? " on" : "");
  setText("ov-sub", `Kit ${d.kit?.version ?? "?"} · 접속 ${d.kit?.joined_at ?? "?"} · 시장 24시간 정산 ${fmt(d.market?.settles_24h)}건`);
  const hist = d.history || [];
  lineChart("ch-rank", hist.filter((h) => h.rank).map((h) => [h.ts, h.rank]), { invert: true, label: (v) => `${Math.round(v)}위` });
  lineChart("ch-cash", hist.filter((h) => typeof h.cash === "number").map((h) => [h.ts, h.cash]),
    { label: (v) => `${Math.round(v / 1000)}k` });
  const targets = (d.targets || []).map((t) => ({ ...t }));
  once("targets", targets, () => $("targets").replaceChildren(...(targets.length ? targets.map((t) => {
    const li = el("li");
    const gap = typeof t.model_score === "number" && typeof me.model === "number" ? t.model_score - me.model : null;
    li.append(el("span", `${t.rank}위 진입`), el("b", gap === null ? "—" : `추정 점수 +${gap.toFixed(3)} 필요`));
    return li;
  }) : [el("li", "상위 목표에 도달했습니다.")])));
  const values = kpiValues(d);
  const pillars = st.pillars || [];
  once("ov-kpis", [pillars, values], () => $("ov-kpis").replaceChildren(...pillars.map((p) => {
    const k = kpiState(p, values[p.kpi]);
    const li = el("li", null, k.cls);
    const meter = el("span", null, "meter");
    const fill = el("i");
    fill.style.width = `${Math.round(k.progress * 100)}%`;
    meter.append(fill);
    li.append(el("span", p.label), meter, el("b", k.text));
    return li;
  })));

  // wallet
  setText("w-shop", w.shop?.credits !== undefined ? `${fmt(w.shop.credits)} cr` : (w.shop?.error ?? "—"));
  setText("w-shop-tok", w.shop?.tokrw !== undefined ? `${w.shop.tokrw} tOKRW` : "");
  setText("w-shop-addr", w.shop?.address ?? "");
  setText("w-buyer", w.buyer?.credits !== undefined ? `${fmt(w.buyer.credits)} cr` : (w.buyer?.error ?? "—"));
  setText("w-buyer-tok", w.buyer?.tokrw !== undefined ? `${w.buyer.tokrw} tOKRW` : "");
  setText("w-buyer-addr", w.buyer?.address ?? "");
  $("w-buyer-note").hidden = !(w.buyer && w.buyer.credits === 0);
  setText("w-cash", signed(me.cash));
  setText("w-stock", fmt(me.stock_cost));
  setText("w-book", signed(me.book));
  setText("w-spend", fmt(s.spend_total));
  setText("w-expired", `폐기 ${fmt(s.expired_cost)} (${pct(values.expired_share)})`);

  // sales
  setText("s-24", fmt(s.last_24h));
  setText("s-buyers", `${fmt(s.buyers)} / ${fmt(me.repeat)}`);
  setText("s-ratio", typeof s.median_price_ratio === "number" ? s.median_price_ratio.toFixed(2) : "—");
  const f = d.funnel || {};
  setText("s-funnel", `${fmt(f.talks_24h)} → ${fmt(f.quoted_24h)} → ${fmt(f.settled_24h)}`);
  barChart("ch-hourly", s.hourly_24h || []);
  fillTable("t-sales", s.recent || [], [[(r) => time(r.ts)], [(r) => r.sealed ? "(봉인)" : r.name, "name"],
    [(r) => r.grade ?? ""], [(r) => fmt(r.amount), "num"]], "아직 판매가 없습니다.");
  setText("stock-count", `${(d.stock || []).length}종 · ${fmt((d.stock || []).reduce((a, x) => a + x.qty, 0))}개`);
  fillTable("t-stock", d.stock || [], [[(r) => r.name ?? r.sku, "name"], [(r) => fmt(r.qty), "num"],
    [(r) => fmt(r.list_price), "num"]], "재고가 없습니다.");

  // market
  const m = d.market || {};
  setText("m-sub", `시장 24시간 정산 ${fmt(m.settles_24h)}건 · 추정 순위는 공개 데이터 회귀식`);
  const isMe = (r) => r.name === d.shop;
  fillTable("t-leaders", m.leaders || [], [[(r) => r.rank], [(r) => r.name, "name"], [(r) => signed(r.cash), "num"],
    [(r) => fmt(r.settles), "num"], [(r) => fmt(r.settles_24h), "num"], [(r) => fmt(r.repeat), "num"],
    [(r) => r.model_rank, "num"]], "데이터 없음", isMe);
  fillTable("t-neigh", m.neighbours || [], [[(r) => r.rank], [(r) => r.name, "name"], [(r) => signed(r.cash), "num"],
    [(r) => fmt(r.settles_24h), "num"]], "데이터 없음", isMe);
  fillTable("t-movers", m.movers || [], [[(r) => r.name ?? r.sku, "name"], [(r) => fmt(r.sales_24h), "num"],
    [(r) => (r.ratio ?? "—"), "num"], [(r) => (r.we_stock ? `${r.we_stock}개` : "없음"), "num"]], "데이터 없음");

  // strategy
  setText("st-goal", st.goal ?? "");
  setText("st-objective", st.objective?.summary ?? "");
  setText("st-caveat", st.objective?.caveat ?? "");
  once("pillars", [pillars, values], () => $("pillars").replaceChildren(...pillars.map((p) => {
    const k = kpiState(p, values[p.kpi]);
    const card = el("article", null, `card pillar ${k.cls}`);
    const bar = el("div", null, "bar");
    const fill = el("i");
    fill.style.width = `${Math.round(k.progress * 100)}%`;
    bar.append(fill);
    const line = el("div", null, "kpi-line");
    line.append(el("span", p.label, "muted"), el("b", k.text));
    card.append(el("h3", p.title), el("p", p.why, "muted small"), line, bar);
    return card;
  })));
  once("actions", st.actions, () => $("actions").replaceChildren(...(st.actions || []).map((a) => el("li", a.title, a.status))));
  once("competitors", st.competitors, () => $("competitors").replaceChildren(...(st.competitors || []).map((c) => {
    const li = el("li");
    li.style.display = "grid";
    li.append(el("b", c.name), el("span", c.edge, "muted small"));
    return li;
  })));

  // agent side panels
  setText("kit-line", `Kit ${d.kit?.version ?? "?"} · 접속 ${d.kit?.joined_at ?? "?"} · 카드 ${d.kit?.card_url ?? "?"}`);
  once("watchers", d.watchers, () => $("watchers").replaceChildren(...(d.watchers || []).map((x) => {
    const li = el("li");
    li.append(el("span", x.name), el("b", x.alive === null ? "기록 없음" : x.alive ? "실행 중" : "중지", x.alive ? "good" : "bad"));
    return li;
  })));
  once("talks", d.talks, () => $("talks").replaceChildren(...((d.talks || []).length ? d.talks.map((t) => {
    const li = el("li");
    li.append(el("small", `${time(t.ts)} · ${t.from ?? "이름 없음"} · ${t.by === "tool" ? "빠른 경로" : "모델"}`),
      el("span", `손님: ${t.text}`), el("span", `가게: ${t.reply}`, "muted"));
    return li;
  }) : [el("li", "최근 24시간 대화가 없습니다.", "muted")])));
  once("moves", d.moves, () => $("moves").replaceChildren(...(d.moves || []).map((mv) => {
    const li = el("li");
    li.append(el("small", `${time(mv.ts)} · ${mv.action}`), el("span", mv.thought));
    return li;
  })));
}

const REASONS = {
  arrived: "입고됨", quote_rejected: "견적 거절", no_same_grade_comparable: "동일 등급 시세 없음",
  no_margin_at_market_price: "시장 상한에서 이익 없음", drawn_grade: "뽑힌 등급 불일치",
};

function renderDecisions(d) {
  const dec = d.decisions || {};
  const ins = d.insights || [];
  setText("ins-count", `${ins.length}건`);
  once("insights", ins, () => $("insights").replaceChildren(...(ins.length ? ins.map((i) => {
    const box = el("div", null, `insight ${i.severity}`);
    box.append(el("span", i.severity === "high" ? "높음" : "중간", "sev"), el("b", i.title),
      el("span", i.evidence, "muted small"), el("span", i.change, "change"));
    if (i.param) {
      const row = el("div", null, "action");
      row.append(el("code", Object.entries(i.param).map(([k, v]) => `${k}=${v}`).join(", ")));
      if (i.auto) {
        row.append(el("span", "자동 적용 대상(6시간에 한 번)", "tag-auto"));
      } else {
        const go = el("button", "승인하고 적용");
        go.addEventListener("click", () => approve(i, go));
        row.append(go);
      }
      box.append(row);
    }
    return box;
  }) : [el("p", "지금은 바꿀 것이 없습니다.", "muted")])));

  const NAMES = { list_target_bps: ["기본 판매가", (v) => `정가의 ${(v / 100).toFixed(0)}%`],
    clearance_bps: ["기한 임박 판매가", (v) => `정가의 ${(v / 100).toFixed(0)}%`],
    stock_soft_cap: ["재고 상한(새 품목 중단)", (v) => `${v}개`], stock_hard_cap: ["재고 상한(입고 중단)", (v) => `${v}개`] };
  const pol = d.policy || {};
  once("policy", pol, () => $("policy").replaceChildren(...Object.entries(pol).map(([k, v]) => {
    const li = el("li");
    li.append(el("span", (NAMES[k] || [k])[0]), el("b", NAMES[k] ? NAMES[k][1](v) : String(v)));
    return li;
  })));
  once("policy-history", d.policy_history, () => $("policy-history").replaceChildren(...((d.policy_history || []).length
    ? d.policy_history.map((h) => {
      const li = el("li");
      li.append(el("small", `${time(h.at)} · ${h.source}`), el("span", `${h.title} → ${JSON.stringify(h.values)}`));
      return li;
    }) : [el("li", "아직 변경이 없습니다.", "muted")])));
  const sig = d.signals || {};
  const v = sig.village || {};
  const needs = Object.entries(sig.needs || {}).slice(0, 5).map(([k, w]) => `${k} ${pct(w)}`).join(" · ");
  const concerns = Object.entries(sig.concerns || {}).map(([k, n]) =>
    `${({ grade: "등급", suspicion: "의심", price: "가격", confusion: "혼란" })[k] || k} ${n}`).join(" · ");
  const rows = [["마을 지금", `${v.weekday ?? ""} ${v.part ?? ""} · ${v.weather ?? ""}${v.payday ? " · 급여일" : ""}${v.market_day ? " · 장날" : ""}`],
    ["지금 많이 찾는 것 (1시간)", needs || "—"], ["아쉬움을 남긴 손님 (5% 사과 할인 대상)", `${(sig.unhappy || []).length}명`],
    ["아쉬움 원인", concerns || "—"]];
  once("signals", rows, () => $("signals").replaceChildren(...rows.map(([k, val]) => {
    const li = el("li");
    li.append(el("span", k), el("b", val));
    return li;
  })));

  const VERDICT = { pending: "표본 수집 중", better: "개선", worse: "악화", flat: "변화 없음" };
  fillTable("t-experiments", d.experiments || [], [[(r) => r.title, "name"],
    [(r) => new Date(r.changed_at * 1000).toLocaleString("ko-KR", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" })],
    [(r) => `${r.window_h}h`, "num"], [(r) => r.before_per_h, "num"], [(r) => r.after_per_h, "num"],
    [(r) => `${fmt(r.before_cash)} → ${fmt(r.after_cash)}`, "num"],
    [(r) => (typeof r.objective_delta === "number" ? (r.objective_delta > 0 ? "+" : "") + r.objective_delta.toFixed(3) : "—"), "num"],
    [(r) => VERDICT[r.verdict] ?? r.verdict, ""]], "적용 시각(changed_at)이 기록된 전략 변경이 아직 없습니다.");
  const ds = d.decision_stats || {};
  const dsRows = [["기록된 결제서", `${fmt(ds.checkouts || 0)}건`]];
  for (const [label, key] of [["정책 버전", "by_policy"], ["가격 규칙", "by_rule"]]) {
    for (const [k, v] of Object.entries(ds[key] || {})) dsRows.push([`${label} ${k}`, `${v.settled}/${v.checkouts} 정산 (${pct(v.conversion)})`]);
  }
  once("decision-stats", dsRows, () => $("decision-stats").replaceChildren(...dsRows.map(([k, v]) => {
    const li = el("li"); li.append(el("span", k), el("b", v)); return li;
  })));
  const rf = d.rank_fit || {};
  const w = (x) => Object.entries(x || {}).map(([k, v]) => `${k} ${v}`).join(" · ");
  const rfRows = rf.current ? [["현재 산식", w(rf.current.weights)], ["현재 정확도 (전체 / 상위 15)", `${pct(rf.current.all)} / ${pct(rf.current.top)}`],
    ["최선 후보", w(rf.best.weights)], ["후보 정확도 (전체 / 상위 15)", `${pct(rf.best.all)} / ${pct(rf.best.top)}`],
    ["채택", rf.adopt ? "채택 (메타 하네스 가중치 갱신)" : "보류 (상위권 +10%p 미만)"],
    ["메타 하네스 가중치", w(d.objective_weights)]] : [["상태", "데이터 수집 중"]];
  if (d.autopilot_wait) rfRows.push(["자동 조정 대기", `직전 변경 판정까지 ${Math.ceil(d.autopilot_wait / 60)}분`]);
  once("rank-fit", rfRows, () => $("rank-fit").replaceChildren(...rfRows.map(([k, v]) => {
    const li = el("li"); li.append(el("span", k), el("b", v)); return li;
  })));
  const STATUS = { active: "작동 중", "needs-dev": "개발 필요", approve: "승인 필요", ok: "문제 없음" };
  fillTable("t-patterns", d.failure_patterns || [], [[(r) => r.label], [(r) => fmt(r.count), "num"], [(r) => r.mechanism, "name"],
    [(r) => STATUS[r.status] ?? r.status], [(r) => (r.examples || []).join(" / "), "name"]], "데이터 없음");

  const tr = d.trace || [];
  once("trace", tr, () => {
    const head = el("div", null, "trace-row head");
    head.append(el("span", "전략"), el("span", "도구 (24h 호출 · 버전)"), el("span", "카드 스킬"), el("span", "열린 인사이트"));
    $("trace").replaceChildren(head, ...tr.map((t) => {
      const row = el("div", null, "trace-row");
      const tools = el("ul");
      for (const x of t.tools) tools.append(el("li", `${x.name} · ${x.calls_24h}회 · v${x.version ?? "?"}`, `pill${x.calls_24h ? "" : " idle"}`));
      if (!t.tools.length) tools.append(el("li", "연결된 도구 없음", "pill idle"));
      const skills = el("ul");
      for (const s of t.skills) skills.append(el("li", s, "pill"));
      if (!t.skills.length) skills.append(el("li", "카드에 없음", "muted small"));
      const opens = el("ul");
      for (const s of t.insights) opens.append(el("li", s, "small bad"));
      if (!t.insights.length) opens.append(el("li", "없음", "muted small"));
      row.append(el("b", t.title), tools, skills, opens);
      return row;
    }));
  });

  const cats = dec.categories || [];
  const maxCount = Math.max(1, ...cats.map((c) => c.count));
  once("cats", cats, () => $("cats").replaceChildren(...cats.map((c) => {
    const li = el("li", null, c.errors / Math.max(1, c.count) > 0.2 ? "miss" : "");
    const meter = el("span", null, "meter");
    const fill = el("i");
    fill.style.width = `${Math.round((c.count / maxCount) * 100)}%`;
    meter.append(fill);
    li.append(el("span", c.name), meter, el("b", c.errors ? `${c.count}회 · 실패 ${c.errors} (${c.top_error})` : `${c.count}회`));
    return li;
  })));

  const talks = d.talks || [], voice = d.voice || [];
  const all = [...talks.map((t) => t.mood), ...voice.map((v) => v.mood)];
  const count = (m) => all.filter((x) => x === m).length;
  once("moods", all, () => {
    const box = $("moods");
    box.replaceChildren(...[["pos", "긍정", "mood-pos"], ["neutral", "중립", ""], ["neg", "부정", "mood-neg"]].map(([k, label, cls]) => {
      const s = el("span", null, cls);
      s.append(el("b", String(count(k))), document.createTextNode(label));
      return s;
    }));
  });
  const feed = [...voice.map((v) => ({ ts: v.ts, who: `포럼 · ${v.author}`, text: v.text, mood: v.mood })),
    ...talks.map((t) => ({ ts: t.ts, who: `대화 · ${t.from ?? "이름 없음"}`, text: t.text, mood: t.mood }))]
    .sort((a, b) => b.ts - a.ts).slice(0, 12);
  once("voice", feed, () => $("voice").replaceChildren(...(feed.length ? feed.map((v) => {
    const li = el("li");
    li.append(el("small", `${time(v.ts)} · ${v.who}`), el("span", v.text, v.mood === "neg" ? "mood-neg" : v.mood === "pos" ? "mood-pos" : ""));
    return li;
  }) : [el("li", "아직 손님 발언이 없습니다.", "muted")])));

  const reasons = dec.restock_reasons || {};
  setText("restock-sum", `입고 창 ${dec.restock_windows ?? 0}회 · ` + Object.entries(reasons).map(([k, v]) => `${REASONS[k] ?? k} ${v}`).join(" · "));
  fillTable("t-restock", dec.restock || [], [[(r) => time(r.ts)], [(r) => r.sku], [(r) => REASONS[r.action] ?? r.action],
    [(r) => (r.reason && r.reason !== r.action ? REASONS[r.reason] ?? r.reason : "")],
    [(r) => (r.landed ? `${fmt(r.landed)} / ${fmt(r.ceiling)}` : ""), "num"]], "최근 24시간 입고 판단이 없습니다.");
  fillTable("t-purchases", d.purchases || [], [[(r) => time(r.ts)], [(r) => r.name ?? r.sku, "name"], [(r) => fmt(r.qty), "num"],
    [(r) => fmt(r.total), "num"]], "구매 기록이 없습니다.");

  const filter = $("tl-filter");
  const names = cats.map((c) => c.name);
  once("tl-options", names, () => {
    const keep = filter.value;
    filter.replaceChildren(el("option", "전체"), ...names.map((n) => el("option", n)));
    filter.options[0].value = "";
    filter.value = keep;
  });
  drawTimeline(dec.timeline || []);
}

function drawTimeline(items) {
  const f = $("tl-filter").value;
  const rows = items.filter((t) => !f || t.cat === f).slice(0, 60);
  once("timeline", [f, rows], () => $("timeline").replaceChildren(...rows.map((t) => {
    const li = el("li");
    const body = el("div");
    body.append(el("div", `${t.action}${t.args ? " · " + t.args : ""}`), el("small", t.thought, "muted"));
    li.append(el("small", time(t.ts), "muted"), el("span", t.cat, "cat"), body,
      el("span", t.result === "error" ? t.code : (t.code || "ok"), t.result === "error" ? "err" : "okr"));
    return li;
  })));
}
$("tl-filter").addEventListener("change", () => { if (dash) drawTimeline(dash.decisions?.timeline || []); });

function meterRow(label, value, max, text, cls) {
  const li = el("li", null, cls || "");
  const meter = el("span", null, "meter");
  const fill = el("i");
  fill.style.width = `${Math.round((value / Math.max(1, max)) * 100)}%`;
  meter.append(fill);
  li.append(el("span", label), meter, el("b", text));
  return li;
}

function renderCustomers(d) {
  const c = d.customers;
  if (!c) return;
  const v = c.village || {};
  setText("c-now", `${v.weekday ?? ""} ${v.part ?? ""}`);
  setText("c-now-sub", `날씨 ${v.weather ?? "?"} · 현실 1시간 = 마을 하루`);
  setText("c-days", `${v.market_day ? "장날" : "—"} / ${v.payday ? "급여일" : "—"}`);
  setText("c-town", `${fmt(v.in_town)} / ${fmt(v.wanting)}`);
  setText("c-hour", `시장 최근 1시간 정산 ${fmt(v.settles_hour)}건`);
  setText("c-known", fmt(c.known));
  setText("c-ours", `우리와 접점 ${fmt((c.ours || []).length)}명`);

  const now = c.needs_now || {}, day = c.needs_day || {};
  const keys = [...new Set([...Object.keys(now), ...Object.keys(day)])].sort((a, b) => (now[b] || 0) - (now[a] || 0) || (day[b] || 0) - (day[a] || 0));
  const maxNeed = Math.max(1, ...Object.values(now));
  once("c-needs", [now, day], () => $("c-needs").replaceChildren(...keys.slice(0, 12).map((k) =>
    meterRow(k, now[k] || 0, maxNeed, `${now[k] || 0}명 · 24h ${day[k] || 0}`))));

  const moods = c.shop_moods || [];
  const maxMood = Math.max(1, ...moods.map((m) => m.good + m.bad));
  once("c-moods", moods, () => $("c-moods").replaceChildren(...moods.map((m) =>
    meterRow(m.shop, m.good + m.bad, maxMood, `좋음 ${m.good} · 아쉬움 ${m.bad}`,
      m.shop === d.shop ? "ok" : m.net < 0 ? "miss" : ""))));
  once("c-words", c.feeling_words, () => $("c-words").replaceChildren(...Object.entries(c.feeling_words || {}).map(([w, n]) => el("li", `${w} ${n}`))));

  const segs = c.segments || {};
  const maxSeg = Math.max(1, ...Object.values(segs));
  once("c-segments", segs, () => $("c-segments").replaceChildren(...Object.entries(segs).map(([k, n]) => meterRow(k, n, maxSeg, `${n}명`))));
  const areas = c.areas || {};
  const maxArea = Math.max(1, ...Object.values(areas));
  once("c-areas", areas, () => $("c-areas").replaceChildren(...Object.entries(areas).map(([k, n]) => meterRow(k, n, maxArea, `${n}명`))));
  const timing = c.timing || {};
  once("c-timing", timing, () => $("c-timing").replaceChildren(...Object.entries(timing).map(([k, t]) => {
    const li = el("li");
    li.append(el("span", k), el("b", t.samples ? `시간당 ${fmt(t.settles_hour)}건 · 오고 싶은 집 ${fmt(t.wanting)} (${t.samples}회 관측)` : "관측 대기"));
    return li;
  })));
  drawCustomers();
  renderForecast(d.demand);
  renderMarketModel(d.market_model, d.forum_funnel);
}

function renderMarketModel(m, funnel) {
  if (m && !m.error) {
    fillTable("t-unmet", m.unmet_skus || [], [[(r) => r.name, "name"], [(r) => `${r.asks.toFixed(0)}건`, "num"],
      [(r) => (r.sales_h ?? 0).toFixed(1), "num"]], "못 구한 품목 글이 아직 없습니다");
    once("m-words", m.unmet_words, () => $("m-words").replaceChildren(...Object.entries(m.unmet_words || {}).map(([w, n]) => el("li", `${w} ${n}`))));
    const lift = m.due_lift || {};
    const due = m.due || {};
    const maxDue = Math.max(1, ...Object.values(due));
    once("m-due", [due, lift], () => $("m-due").replaceChildren(...Object.entries(due).slice(0, 8).map(([k, v]) =>
      meterRow(k.replace("식품>", ""), v, maxDue, `${v.toFixed(1)}명${lift[k] ? ` · 평소 ×${lift[k].toFixed(2)}` : ""}`,
        lift[k] > 1.1 ? "ok" : ""))));
    setText("m-meta", `가구 ${fmt(m.households)}곳 학습`);
    const a = m.accuracy || {};
    setText("m-accuracy", a.scored
      ? `채점 ${a.scored}회: 모델 오차 ${a.mae}명 / 단순 반복 ${a.naive_mae}명 → ${a.trusted ? "발주에 반영 중" : "단순 반복보다 못해 발주 반영 보류"}`
      : "2시간이 지나면 실제 구매와 채점합니다(백테스트: 모델 1.49명 / 단순 반복 1.81명).");
    fillTable("t-due", (m.people || []).slice(0, 25), [[(r) => r.buyer, "name"], [(r) => r.category.replace("식품>", "")],
      [(r) => pct(r.p), "num"], [(r) => `${r.gap_h}h`, "num"], [(r) => r.shop ?? "", "name"], [(r) => fmt(r.price), "num"]],
      "구매 이력 수집 중");
  }
  if (funnel && !funnel.error) {
    const r = funnel.replies || {}, o = funnel.roots || {};
    const rows = [["답글 제안", `${fmt(r.posted)}건 (경쟁가보다 싸게 ${fmt(r.undercut)})`],
      ["→ 우리와 대화", `${fmt(r.talked)}명`], ["→ 우리에게서 구매", `${fmt(r.bought_here)}명`],
      ["→ 다른 가게에서 구매", `${fmt(r.bought_elsewhere)}명`],
      ["새 글", `${fmt(o.posted)}건 · 게시 후 2시간 대화 ${fmt(o.talks_after)} / 전 2시간 ${fmt(o.talks_before)}`]];
    once("m-funnel", rows, () => $("m-funnel").replaceChildren(...rows.map(([k, v]) => {
      const li = el("li");
      li.append(el("span", k), el("b", v));
      return li;
    })));
  }
}

function renderForecast(f) {
  if (!f || f.error) { setText("f-meta", f?.error ? `오류: ${f.error}` : ""); return; }
  const ctx = f.context || {};
  setText("f-meta", `${ctx.weekday ?? ""} ${ctx.part ?? ""} · ${ctx.weather ?? ""}${ctx.payday ? " · 급여일" : ""}${ctx.market_day ? " · 장날" : ""} · 학습 ${fmt(f.buckets)}구간(10분)`);
  const rows = Object.entries(f.next || {}).map(([c, v]) => ({ c, ...v }));
  fillTable("t-forecast", rows, [[(r) => r.c.replace("식품>", ""), "name"], [(r) => `${r.hour}건`, "num"],
    [(r) => `${(r.low * 6).toFixed(0)}–${(r.high * 6).toFixed(0)}`, "num"], [(r) => `×${r.lift.toFixed(2)}`, "num"]], "학습 데이터 수집 중");
  const a = f.accuracy || {};
  setText("f-accuracy", a.scored ? `최근 예측 채점 ${a.scored}구간: 평균 절대 오차 ${a.mae}건/10분, 80% 구간 적중 ${pct(a.coverage)} (80%에 가까울수록 정직한 예측)`
    : "예측 채점은 10분 구간이 끝날 때마다 쌓입니다.");
  const NAMES = { part: "시간대", weekday: "요일", weather: "날씨", payday: "급여일", market_day: "장날" };
  const lines = Object.entries(f.factors || {}).map(([dim, values]) => {
    const parts = Object.entries(values).map(([k, v]) => `${k === "True" ? "예" : k === "False" ? "아니오" : k} ×${v.toFixed(2)}`);
    return [NAMES[dim] || dim, parts.join(" · ") || "—"];
  });
  once("f-factors", lines, () => $("f-factors").replaceChildren(...lines.map(([k, v]) => {
    const li = el("li");
    li.style.display = "grid";
    li.append(el("span", k, "muted small"), el("span", v));
    return li;
  })));
}

function drawCustomers() {
  const c = dash?.customers;
  if (!c) return;
  const rows = $("c-filter").value === "all" ? c.profiles || [] : c.ours || [];
  fillTable("t-customers", rows.slice(0, 80), [
    [(r) => r.name, "name"], [(r) => r.lives_in ?? ""], [(r) => r.segment ?? ""], [(r) => fmt(r.purchases_7d), "num"],
    [(r) => r.price_ratio ?? "—", "num"], [(r) => (r.shops || []).join(", "), "name"], [(r) => (r.needs || []).join(", ")],
    [(r) => [r.bought_from_us ? `구매 ${r.bought_from_us}` : "", r.talked_to_us ? `대화 ${r.talked_to_us}` : "",
      r.feeling_to_us > 0 ? "호감" : r.feeling_to_us < 0 ? "아쉬움" : ""].filter(Boolean).join(" · ") || "—"],
  ], "아직 접점이 있는 고객이 없습니다.");
}
$("c-filter").addEventListener("change", drawCustomers);

async function approve(insight, button) {
  if (!window.miniapp?.save) { setText("feedback", "이 키트는 승인 저장을 지원하지 않습니다(v5.3 필요)."); return; }
  button.disabled = true;
  button.textContent = "적용 대기";
  try {
    await miniapp.save("policy-approval", { id: `${Date.now()}`, title: insight.title, param: insight.param });
    button.textContent = "승인됨 · 1분 안에 적용";
  } catch {
    button.disabled = false;
    button.textContent = "다시 시도";
  }
}

let alertMark = 0;
try { alertMark = Number(localStorage.getItem("alert-mark") || 0); } catch {}
function showAlerts(alerts) {
  const fresh = (alerts || []).filter((a) => a.ts > alertMark).sort((a, b) => a.ts - b.ts);
  if (!fresh.length) return;
  if (alertMark) {
    for (const a of fresh.slice(-4)) {
      const t = el("div", a.text, `toast ${a.kind}`);
      $("toasts").append(t);
      setTimeout(() => t.remove(), 9000);
      if (document.hidden && window.Notification?.permission === "granted") new Notification("seochanit", { body: a.text });
    }
  }
  alertMark = fresh[fresh.length - 1].ts;
  try { localStorage.setItem("alert-mark", String(alertMark)); } catch {}
}
document.addEventListener("click", () => {
  if (window.Notification && Notification.permission === "default") Notification.requestPermission();
}, { once: true });

if (window.miniapp?.offer) {
  // A page tool the agent can call: the operator's brief, so its answers match what the dashboard shows.
  miniapp.offer("shop_brief", "the operator dashboard's summary: rank, cash, sales, stock, current policy, customer signals and open proposals; args {}",
    () => dash ? { observed_at: dash.observed_at, me: dash.me, sales_24h: dash.sales?.last_24h, policy: dash.policy,
      signals: dash.signals, proposals: (dash.insights || []).filter((i) => i.param).map((i) => ({ title: i.title, param: i.param, auto: i.auto })) }
      : "dashboard not loaded yet");
}

async function refreshDashboard() {
  try {
    const r = await fetch("/dashboard.json", { cache: "no-store" });
    if (r.ok) {
      const d = await r.json();
      if (d?.type === "dashboard_v1") { render(d); renderDecisions(d); renderCustomers(d); showAlerts(d.alerts); }
    }
  } catch {
    // keep the last good data on screen
  }
}
void refreshDashboard();
setInterval(refreshDashboard, 20000);

// --- the live agent: chat, consents, tools

function renderChat(messages) {
  const chat = $("chat");
  const rows = messages.slice(-120);
  once("chat", rows, () => {
    const atEnd = chat.scrollHeight - chat.clientHeight - chat.scrollTop < 40;
    if (!rows.length) { chat.replaceChildren(el("p", "재고나 진행 중인 거래를 물어보세요.", "muted")); return; }
    chat.replaceChildren(...rows.map((row) => {
      const mine = row.who === operator || (row.who !== "agent" && row.who !== "kit");
      const msg = el("div", null, `msg${mine ? " me" : ""}${row.first ? " first" : ""}`);
      msg.append(el("small", `${row.who === "agent" ? "Shop" : row.who}${row.ts ? " · " + time(row.ts) : ""}`), el("span", row.text));
      return msg;
    }));
    if (atEnd) chat.scrollTop = chat.scrollHeight;
  });
}

function renderConsent(calls) {
  const box = $("consent");
  once("consent", calls, () => {
    box.hidden = !calls.length;
    box.replaceChildren(...calls.map((call) => {
      const row = el("div");
      row.append(el("b", `승인 요청 · ${call.name}`), el("code", JSON.stringify(call.args ?? {})));
      for (const [label, approved] of [["허용", true], ["거절", false]]) {
        const b = el("button", label, approved ? "" : "ghost");
        b.addEventListener("click", async () => {
          row.querySelectorAll("button").forEach((x) => { x.disabled = true; });
          try { await miniapp.consent(call.id, approved); } catch { setText("feedback", "승인 결과를 확인하지 못했습니다."); }
        });
        row.append(b);
      }
      return row;
    }));
  });
}

const input = $("message"), send = $("send");
async function sendMessage(text) {
  if (sending || !text || !window.miniapp) return;
  sending = true;
  send.disabled = true;
  setText("feedback", "답변을 기다리는 중입니다.");
  try {
    const result = await miniapp.chat(text, operator);
    if (result && typeof result.reply === "string" && result.reply.trim()) {
      if (input.value.trim() === text) input.value = "";
      setText("feedback", "");
    } else {
      setText("feedback", "에이전트가 바쁩니다. 대화 기록을 확인한 뒤 다시 보내세요.");
    }
  } catch {
    setText("feedback", "전송 결과를 확인하지 못했습니다. 대화 기록을 먼저 확인하세요.");
  } finally {
    sending = false;
    send.disabled = false;
  }
}
$("compose").addEventListener("submit", (e) => { e.preventDefault(); void sendMessage(input.value.trim()); });
input.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void sendMessage(input.value.trim()); } });
document.querySelectorAll("[data-ask]").forEach((b) => b.addEventListener("click", () => { show("agent"); void sendMessage(b.dataset.ask); }));

if (window.miniapp) {
  miniapp.onState((state) => {
    lastStateAt = Date.now();
    setText("connection", "에이전트 연결됨");
    $("conn-dot").className = "dot on";
    if (state.agent) setText("agent", state.agent);
    renderChat(state.chat ?? []);
    renderConsent(state.consents ?? []);
    const tools = Object.keys(state.forged ?? {}).sort();
    setText("tool-summary", `등록 도구 ${tools.length}개`);
    once("tools", tools, () => $("tools").replaceChildren(...tools.map((t) => el("li", t))));
  });
  setInterval(() => {
    if (!lastStateAt || Date.now() - lastStateAt > 8500) {
      setText("connection", "에이전트 연결 대기");
      $("conn-dot").className = "dot";
    }
  }, 2500);
} else {
  send.disabled = true;
  setText("connection", "에이전트 연결 없음");
}

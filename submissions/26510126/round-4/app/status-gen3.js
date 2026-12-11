// 3세대 현황(12/02): /status.json(app_gen3.py가 30초마다 씀)을 읽어 그린다. 형식은 design/gen3-status/status-gen3.sample.json과 같다.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n) => (n == null ? "—" : Number(n).toLocaleString("ko-KR"));
  const num = (n) => `<span class="num">${fmt(n)}</span>`;
  const withUnit = (n, u) => (n == null ? '<span class="num">—</span>' : `${num(n)}${u}`);
  const SRC = "/status.json";   // written every 30 s by app_gen3.py
  // 에이전트 파일은 영어. 한국어가 있으면 먼저, 원문은 접어서. 못 옮긴 줄은 원문 그대로(지어낸 번역 없음).
  const bi = (x, cls = "") => {
    const by = x.ko_by === "model" ? '<span class="tr" title="모델이 옮긴 문장">옮김</span>' : "";
    if (x.ko) return `<p class="${cls}">${esc(x.ko)}${by}</p><details class="orig"><summary>영어 원문</summary><p lang="en">${esc(x.en)}</p></details>`;
    return `<p class="${cls}" lang="en">${esc(x.en)}</p>${x.wait ? '<p class="tr-wait">아직 옮기지 못해 원문 그대로 보여요</p>' : ""}`;
  };
  const hhmm = (t) => `${String(t.getHours()).padStart(2, "0")}:${String(t.getMinutes()).padStart(2, "0")}`;

  const BLANK = document.getElementById("main").innerHTML;     // redrawn from this every 30 s
  function load() {
   fetch(SRC, { cache: "no-store" })
    .then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then((d) => {
      const open = [...document.querySelectorAll("details[id]")].filter((x) => x.open).map((x) => x.id);
      const origs = document.querySelector(".orig-all[aria-pressed=true]") != null;
      const y = document.getElementById("pane")?.scrollTop;
      document.getElementById("main").innerHTML = BLANK;
      render(d);
      loadFlags();
      loadAuto();
      open.forEach((id) => { const x = document.getElementById(id); if (x) x.open = true; });
      if (origs) document.querySelectorAll(".orig-all").forEach((b) => b.click());
      if (y != null) document.getElementById("pane").scrollTop = y;
      const age = Date.now() / 1000 - Date.parse(d.generated_at) / 1000;
      window.appHeader?.set(age > 120 ? "off" : "on", Date.parse(d.generated_at) / 1000);
    })
    .catch((e) => {
      window.appHeader?.set("off");
      $("failed").hidden = false;
      $("failed").textContent = `설계 자료를 읽지 못했어요 (${e.message}). 가게는 이 화면과 상관없이 돌아가요. 잠시 뒤 새로 고쳐 보세요.`;
      document.querySelectorAll("main > section, main > .toc").forEach((s) => (s.hidden = true));
    });
  }
  load();
  setInterval(() => { if (!document.getElementById("flags-wrap")?.contains(document.activeElement)) load(); }, 30000);

  // 12/09 (owner): 설계 › 스위치 (app/flags-ui.js, shared with 운영). Redrawn with the page every 30 s; a box with focus
  // in it is left alone (the 30 s redraw above skips then).
  function loadFlags() {
    const box = $("flags-box");
    if (!box || !window.FlagsUI) return;
    FlagsUI.session().then(() => FlagsUI.mount(box, {
      readonly: true, level: 3,                      // 12/09 review: 설계 reads the values; 운영 changes them
      onSummary: (t) => { $("sum-flags").textContent = t; },
      onLoad: (ok) => { $("flags-wrap").hidden = !ok; },
    }));
  }
  loadFlags();  // standalone

  // 12/09 (owner: "마켓 앱에도 구조 반영해주게"): 설계 › 자동으로 도는 것. /structure.json is written every 10 min by
  // Hermes (r4g3_structure.py): who runs what, how often, alive now or when it last ran, and who notices when it dies.
  function loadAuto() {
    const box = $("auto");
    if (!box) return;
    fetch("/structure.json", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!d) return;
      const two = (n) => String(n).padStart(2, "0");
      const t = (s) => { if (!s) return ""; const x = new Date(s * 1000); return `${x.getMonth() + 1}/${x.getDate()} ${two(x.getHours())}:${two(x.getMinutes())}`; };
      // 12/10 design fix F4: a row that runs on its own (it has a cadence) but has nothing to show says so
      const unknown = (r) => r.cadence && r.enabled !== false && r.alive == null && !r.status && !r.last;
      const state = (r) => r.enabled === false ? '<span class="st off">꺼 둠</span>'
        : r.alive === true ? '<span class="st on">도는 중</span>'
        : r.alive === false ? '<span class="st bad">멈춤</span>'
        : r.status === "ok" ? `<span class="st on">마지막 ${t(r.last)}</span>`
        : r.status ? `<span class="st bad">${esc(r.status)} ${t(r.last)}</span>`
        : r.last ? `<span class="st">마지막 ${t(r.last)}</span>`
        : unknown(r) ? '<span class="st off">아직 기록 없음</span>' : "";
      let down = 0, unk = 0;
      box.innerHTML = d.groups.map((g) => {
        down += g.rows.filter((r) => r.enabled !== false && (r.alive === false || (r.status && r.status !== "ok"))).length;
        unk += g.rows.filter(unknown).length;
        // 12/10 F20: group titles are h3 (the folds sit under the h2 어떤 구조로; a summary is not a heading)
        return `<h3 class="auto-g">${esc(g.title)}</h3><p class="auto-who">${esc(g.who)}</p><ul class="auto-list">${g.rows.map((r) => `<li>
          <div class="auto-t"><span class="nm">${esc(r.name)}</span><span class="cq">${esc(r.what || "")}${r.cadence ? ` · <span class="num">${esc(r.cadence)}</span>` : ""}</span>
          ${r.facts ? `<span class="cq">${esc(r.facts)}</span>` : ""}
          ${r.watcher ? `<span class="auto-w">멈추면: ${esc(r.watcher)}</span>` : ""}</div><div class="auto-s">${state(r)}</div></li>`).join("")}</ul>`;
      }).join("");
      $("auto-note").textContent = `${d.note} ${t(d.generated_at)} 기준, Hermes가 10분마다 새로 써요.`;
      // 12/09 Fable 8: the watcher's watcher. This table is written by Hermes; an old table means Hermes stopped.
      const age = Math.round((Date.now() / 1000 - d.generated_at) / 60);
      const unkT = unk ? `, 기록이 없어 확인 못 한 것 ${unk}개` : "";
      $("sum-auto").textContent = age > 30 ? `Hermes가 ${age}분째 멈춤: 경보·감시도 멈췄을 수 있어요`
        : down ? `멈춘 것 ${down}개${unkT}` : unk ? `멈춘 것 없음${unkT}` : "모두 도는 중";
      $("sum-auto").classList.toggle("bad", age > 30 || down > 0);
      $("auto-wrap").hidden = false;
    }).catch(() => {});
  }
  loadAuto();

  function render(d) {
    if (d.sample) { $("sample").hidden = false; $("sampletext").textContent = d.sample_note; }
    const at = new Date(d.generated_at);
    $("asof").innerHTML = `<span class="num">${at.getMonth() + 1}/${at.getDate()} ${hhmm(at)}</span> 기준`;

    // 지금
    const p = d.pulse;
    const hr = (v) => (v == null ? '<span class="num">—</span>' : `${num(v)}시간`);
    // 12/03 (owner): the full 지금 moved to the 가게 tab's sign (cards.js 'sign'); here one line stays, with the rank
    const rk = p.rank, quiet = p.no_checkout_hours;
    $("pulse").innerHTML = `<span class="mascot" data-mood="${!p.can_sell ? (p.self_stop ? "worry" : "empty") : quiet != null && quiet >= 6 ? "wait" : "happy"}" aria-hidden="true"></span>
      <span><b>${p.can_sell ? "팔 수 있어요" : "지금은 팔지 못해요"}</b>${p.can_sell ? "" : ` <span class="tag stop">${p.self_stop ? "스스로 멈춤" : "판매 멈춤"}</span>`}
      · 결제서 없이 ${quiet == null ? "기록 없음" : hr(quiet)}${p.longest_hold_hours != null ? ` · 묶인 유닛 최장 ${hr(p.longest_hold_hours)}` : ""}${rk ? ` · 순위 ${num(rk.rank)}${rk.of ? " / " + fmt(rk.of) : ""}` : ""}
      <a class="to-sign" href="/stock.html">가게 간판에서 자세히</a></span>`;
    if (d.metrics_error) $("pulse").insertAdjacentHTML("afterend", `<p class="was">숫자 계산이 이번에 실패해 마지막으로 성공한 값을 보여요: ${esc(d.metrics_error)}</p>`);

    // 지키는 것
    $("purpose").innerHTML = esc(d.purpose).replace("다시 찾는 가게", "<mark>다시 찾는 가게</mark>").replace("끝까지 완주", "<mark>끝까지 완주</mark>");
    $("principles").innerHTML = d.principles.map((x, i) =>
      `<li><span class="i" aria-hidden="true">${"①②③④⑤"[i]}</span><span><b>${esc(x.k)}</b>${esc(x.t)}</span></li>`).join("");
    $("never").innerHTML = d.never.map((x) => `<li>${esc(x)}</li>`).join("");
    const g = d.goal;
    const frozen = /확정 전/.test(g.frozen_since) ? `얼리기 ${esc(g.frozen_since)}` : `${esc(g.frozen_since)}부터 얼림`;
    $("goalline").innerHTML = `<span class="gl1">goal ${num(g.chars)} / ${num(g.limit)}자${g.chars > g.limit ? " (한도 넘음)" : ""}</span>
      <span class="gl2">3세대 개정 ${g.revisions_gen3 == null ? "—" : num(g.revisions_gen3) + "회"}, ${frozen}${g.chars && String(g.gen2).startsWith(fmt(g.chars)) ? "" : `. 2세대는 ${esc(g.gen2)}`}</span>`;

    // 구조: 메모리
    $("layers").innerHTML = d.memory.map((m) => {
      const pct = m.limit ? Math.min(100, Math.round((m.size / m.limit) * 100)) : null;
      const over = m.limit && m.size > m.limit;
      const meter = m.limit ? `<div class="meter${over ? " over" : ""}" role="img" aria-label="한도 ${fmt(m.limit)}${esc(m.unit)} 중 ${fmt(m.size)}${over ? ", 한도를 넘음" : ""}"><i style="width:${pct}%"></i></div>${over ? `<p class="overnote">한도의 ${(m.size / m.limit).toFixed(1)}배</p>` : ""}` : "";
      return `<li class="layer" id="mem-${esc(m.id)}">
        <div class="nm">${esc(m.ko)}<small lang="en">${esc(m.name)}</small></div>
        <div class="qty">${num(m.size)}${m.limit ? ` / ${fmt(m.limit)}` : ""}${esc(m.unit)}</div>
        ${meter}
        <div class="meta"><b>${esc(m.file)}</b>, ${esc(m.writer)}<br>매 호출에 ${esc(m.loaded)} 실려요. 마지막으로 바뀐 때: ${esc(m.age)}${m.age_note ? ` (${esc(m.age_note)})` : ""}</div>
      </li>`;
    }).join("");
    const w = d.memory.find((m) => m.id === "working"), pr = d.memory.find((m) => m.id === "procedural");
    if (d.summary_slots) {
      const host = document.querySelector("#mem-working .meta");
      host.insertAdjacentHTML("afterend", `<div class="slots"><p class="slots-h">지금 쓰는 기억의 칸 <button type="button" class="orig-all" aria-pressed="false">영어 원문 모두 보기</button></p><ul>${d.summary_slots.map((s) =>
        `<li><span class="sk-kind">${esc(s.ko_kind)}</span><div class="clamp">${bi(s, "slot-v")}</div><span class="ev">${s.ev === "근거 없음" ? "근거 없음" : `근거 <code>${esc(s.ev)}</code>`}</span></li>`).join("")}</ul></div>`);
    }
    $("sum-mem").innerHTML = `요약 ${num(w.size)} / ${fmt(w.limit)}자, 활성 도구 ${num(pr.size)} / ${fmt(pr.limit)}`;

    $("cycle").innerHTML = d.cycles.map((c) => `<li>
        <span class="when">${esc(c.when)}</span><span class="who">${esc(c.who)}</span>
        <p>${esc(c.what)}</p>
        <div class="foot"><span class="tag">승인: ${esc(c.approval)}</span><span>마지막 ${esc(c.last)}</span>${c.next ? `<span>다음 ${esc(c.next)}</span>` : ""}</div>${c.error ? `<p class="was">마지막 회차는 실패해 건너뛰었어요: <span lang="en">${esc(c.error)}</span></p>` : ""}
      </li>`).join("");
    const c2 = d.cycles[1];
    $("sum-cycle").innerHTML = `교훈 고정화 마지막 <span class="num">${esc(c2.last)}</span>, 다음 ${esc(c2.next || "—")}`;

    const countOf = (c) => {
      const parts = [];
      if (c.refused != null) parts.push(`${num(c.refused)}<span class="u">회 거부</span>`);
      if (c.released != null) parts.push(`${num(c.released)}<span class="u">회 해제</span>`);
      if (c.warned) parts.push(`${num(c.warned)}<span class="u">회 경고</span>`);
      return parts.length ? parts.join(" ") : '<span class="u">셀 수 없음</span>';
    };
    $("checks").innerHTML = d.checks.map((c) => `<div class="check" id="check-${esc(c.id)}">
        <span class="nm">${esc(c.name)}</span>
        <span class="cq">${esc(c.q)}. 걸리면 ${esc(c.on_fail)}.</span>
        <div class="cnt">${countOf(c)}</div>
        <span class="basis">${d.sample ? "표본: " : ""}${esc(c.basis)}</span>
      </div>`).join("");
    const tot = d.checks.reduce((a, c) => a + (c.refused || 0) + (c.released || 0) + (c.warned || 0), 0);
    $("sum-checks").innerHTML = `${d.sample ? "표본 " : ""}${num(tot)}회 걸림`;

    // 12/08: 메타 하네스 (도구는 에이전트가 만들고, 키트는 잘 만들고 고르게 돕는다)
    const m = d.meta;
    $("meta-wrap").hidden = !m;
    if (m) {
      // 12/10 design fix (research/meta-harness-criterion-20261210.md §7): two groups under h3 headings, the M number
      // before each name, the state as a tail (never in the name), each card's own start, Latin words in Pretendard
      const lat = window.FlagsUI?.lat || esc;
      const TAIL = { off: "(꺼짐)", shadow: "(기록만)", ab: "(손님 절반)" };
      const card = (it) => `<div class="check" id="meta-${esc(it.id)}">
          <span class="nm">${lat(it.id + " " + it.name)}${TAIL[it.state] ? ` <span class="u">${TAIL[it.state]}</span>` : ""}</span>
          <span class="cq">${lat(it.q)}.</span>
          <div class="cnt">${it.count.map(([n, u]) => `${num(n)}<span class="u">${esc(u)}</span>`).join(" ")}</div>
          <span class="basis">${lat(it.why)}.</span>
          ${(it.detail || []).length ? `<span class="basis">${lat(it.detail.join(", "))}</span>` : ""}
          <span class="basis">${esc(it.since_note || "")}</span>
        </div>`;
      const byId = Object.fromEntries(m.items.map((it) => [it.id, it]));
      $("meta").innerHTML = m.groups ? m.groups.map((g) => `<h3 class="auto-g">${esc(g.title)}</h3>
          <div class="checks">${g.ids.filter((i) => byId[i]).map((i) => card(byId[i])).join("")}</div>`).join("")
        : `<div class="checks">${m.items.map(card).join("")}</div>`;      // a status.json from before 12/10
      if (m.title) $("meta-title").textContent = m.title;
      $("meta-note").textContent = m.note;
      const n = m.summary || { on: m.items.filter((it) => it.on).length, off: m.items.filter((it) => !it.on).length };
      $("sum-meta").textContent = `켜짐 ${n.on || 0}${n.ab ? ` · 손님 절반 ${n.ab}` : ""} · 기록만 ${n.shadow || 0} · 꺼짐 ${n.off || 0}`;
    }

    const s = d.supervisor;
    $("sup").innerHTML = [["경보 경로", s.alert_paths, "길"], ["새 종류로 깨움", s.woke_new_kind, "회"], ["지시", s.directives, "건"], ["넛지", s.nudges, "회 (보류)"]]
      .map(([k, v, u]) => `<div><dt>${k}</dt><dd>${withUnit(v, u)}</dd></div>`).join("");
    $("sup-gen2").textContent = "2세대는 " + s.gen2;
    $("sum-sup").innerHTML = `지시 ${num(s.directives)}건, 넛지 ${num(s.nudges)}회`;

    // 1→2 (12/03, owner): 2세대가 바꾼 것이 제목, 1세대는 한 줄 이력, 그 뒤는 2세대에서 일어난 일
    $("fixlist1").innerHTML = (d.fixes_gen1 || []).map((f) => `<li class="fix">
        <p class="g3">${esc(f.gen2)}</p>
        <p class="g2"><span class="lab">1세대</span> ${esc(f.gen1)}. ${esc(f.gen1_why)}</p>
        <p class="g2 after"><span class="lab">그 뒤</span> ${esc(f.after)}</p>
      </li>`).join("");
    $("fixlist1").closest(".panel").hidden = $("h-fix12").hidden = !(d.fixes_gen1 || []).length;

    // 2→3: 장치가 제목, 2세대는 한 줄 이력
    const target = { pulse: "now" };
    const linkName = { pulse: "지금 칸", "check-hold": "홀딩 만료 검사", "check-price": "가격 단위 검사", "mem-procedural": "하는 법 층", v2: "V2 질문" };
    const fold = { "check-hold": "fold-checks", "check-price": "fold-checks", "mem-procedural": "fold-mem" };
    $("fixlist").innerHTML = d.fixes.map((f) => `<li class="fix">
        <p class="g3">${esc(f.gen3)}</p>
        <p class="g2"><span class="lab">${esc(f.from || "2세대")}</span> ${esc(f.gen2)}. ${esc(f.gen2_why)}</p>
        <div class="now"><span>${esc(f.now_label)}: ${f.now == null ? '<span class="num">—</span>' : `<span class="num big">${esc(f.now)}</span>`}
          <span class="was">(${esc(f.from || "2세대")} ${esc(f.gen2_value)})</span></span>
          <a href="#${esc(target[f.link] || f.link)}" data-open="${esc(fold[f.link] || "")}">${esc(linkName[f.link])} 보기</a></div>
      </li>`).join("");
    $("fixlist").addEventListener("click", (e) => {
      const a = e.target.closest("a[data-open]");
      if (a && a.dataset.open) $(a.dataset.open).open = true;
    });

    // 교훈: 바뀐 것 먼저
    const order = { "새로": 0, "굳어짐": 1, "옅어짐": 2, "빠짐": 3, "그대로": 4 };
    const stc = { "새로": "new", "굳어짐": "firm", "옅어짐": "fade", "빠짐": "gone", "그대로": "" };
    const lessons = [...d.lessons].sort((a, b) => order[a.state] - order[b.state]);
    const cnt = {};
    lessons.forEach((l) => { if (l.state !== "그대로") cnt[l.state] = (cnt[l.state] || 0) + 1; });
    const changes = Object.entries(cnt).map(([k, v]) => `${k} ${v}`).join(", ");
    $("since").innerHTML = `<span>${esc(d.lessons_since)}</span>` + Object.entries(cnt).map(([k, v]) => `<span class="st ${stc[k]}">${k} ${v}</span>`).join("");
    $("since-link").classList.toggle("quiet", !lessons.length);
    if (!lessons.length) $("since-link").removeAttribute("href"); else $("since-link").setAttribute("href", "#learn");
    $("since-link").innerHTML = (!lessons.length ? "교훈은 키트의 첫 고정화 뒤부터 생겨요" :
      changes ? `${esc(d.lessons_since)} 교훈: ${esc(changes)}` : `${esc(d.lessons_since)} 바뀐 교훈 없음`) + ' <span aria-hidden="true">›</span>';
    if (!lessons.length) { $("lessons").innerHTML = '<li class="lesson"><p>아직 교훈이 없어요. 키트의 고정화 호출이 처음 돈 뒤부터 생겨요.</p></li>'; document.querySelector(".lhead .orig-all")?.setAttribute("hidden", ""); }
    else $("lessons").innerHTML = lessons.map((l) => {
      const wv = Math.round(l.belief * 100), pw = l.prev == null ? null : Math.round(l.prev * 100);
      const delta = l.prev == null ? "새로 생김" : l.prev === l.belief ? "그대로" : `지난 읽기 ${l.prev.toFixed(2)}`;
      return `<li class="lesson ${l.state === "빠짐" ? "gone" : ""}">
        <div class="top"><span class="id">${esc(l.id)}</span><span class="st ${stc[l.state] ?? ""}">${esc(l.state)}</span></div>
        ${bi(l)}
        <div class="belief"><span class="bar" aria-hidden="true"><i style="width:${wv}%"></i>${pw == null ? "" : `<b style="left:calc(${pw}% - 1px)"></b>`}</span>
          <span>믿음 ${num(l.belief.toFixed(2))} (${delta})${l.ev != null ? `, 근거 ${num(l.ev)}건` : ""}${l.why ? `, ${esc(l.why)}` : ""}</span></div>
        ${l.evidence ? `<details class="orig"><summary>근거</summary>${l.evidence_ko ? `<p>${esc(l.evidence_ko)}</p>` : ""}<p lang="en">${esc(l.evidence)}</p></details>` : ""}
      </li>`;
    }).join("");

    requestAnimationFrame(() => document.querySelectorAll(".clamp").forEach((c) => {   // long slots: two lines, then 더 보기
      const v = c.querySelector(".slot-v");
      if (!v || v.scrollHeight <= v.clientHeight + 2 || c.querySelector(".more")) return;
      c.insertAdjacentHTML("beforeend", '<button type="button" class="more" aria-expanded="false">더 보기</button>');
      const b = c.querySelector(".more");
      b.addEventListener("click", () => { const o = c.classList.toggle("open"); b.setAttribute("aria-expanded", String(o)); b.textContent = o ? "접기" : "더 보기"; });
    }));
    document.querySelectorAll(".orig-all").forEach((b) => { if (!b.closest(".panel, .fold-wrap, .slots").querySelector("details.orig")) b.hidden = true; });
    document.querySelectorAll(".orig-all").forEach((b) => b.addEventListener("click", () => {
      const scope = b.closest(".panel, .fold-wrap"), open = b.getAttribute("aria-pressed") !== "true";
      scope.querySelectorAll("details.orig").forEach((x) => (x.open = open));
      b.setAttribute("aria-pressed", String(open)); b.textContent = open ? "영어 원문 모두 접기" : "영어 원문 모두 보기";
    }));

    // 숫자의 흐름: 1세대 점, 2세대 점선, 3세대 실선 (12/03: 11/24~11/28은 1세대로 나눔)
    const days = d.metrics_days;
    if (d.metrics.some((m) => (m.gen3 || []).some((x) => x != null))) $("mlegend").insertAdjacentHTML("beforeend", ' <span class="key-solid"></span> 3세대');
    $("metrics").innerHTML = d.metrics.map((m) => {
      const p1 = (m.gen1 || []).map((v, i) => [i, v]).filter(([, v]) => v != null);
      const pts = m.gen2.map((v, i) => [i, v]).filter(([, v]) => v != null);
      const p3 = (m.gen3 || []).map((v, i) => [i, v]).filter(([, v]) => v != null);
      const g3 = p3.map((q) => q[1]);
      const last = pts.length ? pts[pts.length - 1] : null;
      const n = Math.max(days.length, (m.gen1 || []).length, m.gen2.length, (m.gen3 || []).length);
      let chart;
      if (p1.length < 2 && pts.length < 2 && p3.length < 2) {
        chart = `<div class="empty">${p3.length ? "3세대 한 번 잼" : pts.length ? "2세대 한 번 잼" : "앞 세대에는 재지 않았어요"}</div>`;
      } else {
        const W = 300, H = 56, pad = 5, max = Math.max(...p1.map((q) => q[1]), ...pts.map((q) => q[1]), ...p3.map((q) => q[1])) || 1;
        const X = (i) => pad + (i * (W - 2 * pad)) / (n - 1);
        const Y = (v) => H - pad - (v / max) * (H - 2 * pad);
        const line = (ps) => ps.map(([i, v], k) => `${k ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join(" ");
        const say = (ps, who) => ps.length ? `${who} ` + ps.map(([i, v]) => `${days[i] || i + 1 + "일째"} ${fmt(v)}`).join(", ") : "";
        const label = `${m.name} (${m.unit}). ` + [say(p1, "1세대"), say(pts, "2세대"), say(p3, "3세대")].filter(Boolean).join(". ");
        chart = `<div class="cw"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(label)}">
            <line x1="${pad}" x2="${W - pad}" y1="${H - pad}" y2="${H - pad}" stroke="var(--line)" stroke-width="1" vector-effect="non-scaling-stroke"/>
            ${p1.length > 1 ? `<path d="${line(p1)}" fill="none" stroke="var(--text-mute)" stroke-width="1.6" stroke-dasharray="0.5 4" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>` : ""}
            ${pts.length > 1 ? `<path d="${line(pts)}" fill="none" stroke="var(--text-mute)" stroke-width="1.6" stroke-dasharray="5 4" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>` : ""}
            ${p3.length > 1 ? `<path d="${line(p3)}" fill="none" stroke="var(--chart)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>` : ""}
          </svg>
          ${p3.length ? `<span class="enddot" style="left:${(X(p3[p3.length - 1][0]) / W * 100).toFixed(1)}%;top:${Y(p3[p3.length - 1][1]).toFixed(0)}px" aria-hidden="true"></span>` : ""}</div>
          <div class="axis" aria-hidden="true"><span>${days[0]}</span><span>최고 ${fmt(max)}</span><span>${days[n - 1] || n + "일째"}</span></div>`;
      }
      const now = g3.length ? `${num(g3[g3.length - 1])} ${esc(m.unit)}` : `<span class="pending">3세대 —</span>`;
      return `<div class="metric">
          <div class="hd"><span class="nm">${esc(m.name)}</span><span class="last">${now}</span></div>
          ${chart}
          <p class="why">${esc(m.why)}</p>
          <p class="note">${last ? `2세대 마지막 ${fmt(last[1])} ${esc(m.unit)}` : ""}${m.note ? `${last ? ". " : ""}${esc(m.note)}` : ""}</p>
        </div>`;
    }).join("");
    if (d.metrics_axis_note) $("metrics").insertAdjacentHTML("afterend", `<p class="was">${esc(d.metrics_axis_note)}</p>`);

    // 21시 하루 정리 (digests/ + .kit/digest-ko/): 한국어가 있으면 한국어, 없으면 원문
    if (d.digest && d.digest.lines?.length) {
      const body = d.digest.lines.map((x) => {
        const t = x.ko || x.en, h = /^#/.test(x.en);
        return h ? `<p class="dg-h"${x.ko ? "" : ' lang="en"'}>${esc(t.replace(/^#+\s*/, ""))}</p>` : `<p${x.ko ? "" : ' lang="en"'}>${esc(t)}${x.ko_by === "model" ? '<span class="tr" title="모델이 옮긴 문장">옮김</span>' : ""}</p>`;
      }).join("");
      $("lessons").closest(".panel").insertAdjacentHTML("afterend", `<div class="sk-frame fold-wrap" data-sk="digest"><details class="fold" id="fold-digest">
        <summary><span class="ft">21시 하루 정리</span><span class="fs">${esc(d.digest.day)}</span></summary>
        <div class="digest">${body}</div><details class="orig"><summary>영어 원문</summary>${d.digest.lines.map((x) => `<p lang="en">${esc(x.en)}</p>`).join("")}</details></details></div>`);
    }

    // V2: 능력마다 tbody
    const v = d.v2;
    const mark = (x) => (x == null ? ["·", "아직 안 잼"] : x === "na" ? ["–", "해당 없음"] : x === 1 ? ["●", "기억함"] : x === 0.5 ? ["◐", "일부"] : ["○", "놓침"]);
    const sum = (k) => v.abilities.reduce((a, ab) => a + ab.q.reduce((b, q) => b + (typeof q[k] === "number" ? q[k] : 0), 0), 0);
    const any = v.abilities.some((ab) => ab.q.some((q) => q[3] != null));
    const bodies = v.abilities.map((ab) => `<tbody>
        <tr class="ab-row"><th scope="rowgroup" colspan="3"><span class="ab">${esc(ab.name)}</span> <span class="en" lang="en">${esc(ab.en)}</span></th></tr>
        ${ab.q.map((q) => {
          const [m1, t1] = mark(q[2]), [m2, t2] = mark(q[3]);
          return `<tr><th scope="row"><span class="qid">${esc(q[0])}</span>${esc(q[1])}</th>
            <td class="m"><span aria-hidden="true">${m1}</span><span class="sr-only">${t1}</span></td>
            <td class="m"><span aria-hidden="true">${m2}</span><span class="sr-only">${t2}</span></td></tr>`;
        }).join("")}</tbody>`).join("");
    $("v2table").innerHTML = `<caption>기준선 ${esc(v.baseline_at)}. 재측정 ${v.remeasure_at ? esc(v.remeasure_at) : "예정: " + esc(v.remeasure_plan)}</caption>
      <thead><tr><th scope="col">질문</th><th scope="col" class="m">기준선</th><th scope="col" class="m">재측정</th></tr></thead>
      ${bodies}
      <tfoot><tr><th scope="row">기억한 질문</th><td class="m num">${fmt(sum(2))}</td><td class="m num">${v.remeasure_total != null ? fmt(v.remeasure_total) : any ? fmt(sum(3)) : "—"}</td></tr></tfoot>`;
    if (v.remeasure_note) $("v2table").insertAdjacentHTML("afterend", `<p class="was">${esc(v.remeasure_note)}</p>`);   // 12/03: questions changed

    const h = location.hash.slice(1); if (!window.g3Drawn && /^fold-/.test(h) && $(h)) { $(h).open = true; $(h).scrollIntoView(); }
    window.g3Drawn = true;

    // 지나온 세대 (12/03, owner): 세대마다 기간, 한 줄, 대표 숫자, 어떻게 끝났나
    const gens = d.generations || [];
    $("gens").innerHTML = gens.map((g) => `<li class="gen">
        <p class="gh"><span class="gn">${esc(g.name)}</span> <span class="num gs">${esc(g.span)}</span></p>
        <p class="gl">${esc(g.line)}</p>
        ${g.facts.length ? `<dl class="kvs">${g.facts.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>` : '<p class="was"><a href="#now">지금 칸 보기</a></p>'}
        ${g.end ? `<p class="was">${esc(g.end)}</p>` : ""}
      </li>`).join("");
    $("sum-gens").textContent = gens.length ? gens.map((g) => g.name).join(" → ") : "";
    $("fold-gens").closest(".fold-wrap").hidden = !gens.length;

    // 12/03 (owner): no source-file lines on any page; the notes that sat under the old 자료 출처 table stay
    $("foot-notes").innerHTML = [d.lessons_note, d.translate_note].filter(Boolean).map((t) => `<p class="was">${esc(t)}</p>`).join("");
  }
})();

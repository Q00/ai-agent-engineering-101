// 3세대 현황 탭 프로토타입: status-gen3.sample.json 하나를 읽어 그린다. 2단계에서는 같은 형식의 status.json으로 바꾼다.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n) => (n == null ? "—" : Number(n).toLocaleString("ko-KR"));
  const num = (n) => `<span class="num">${fmt(n)}</span>`;
  const withUnit = (n, u) => (n == null ? '<span class="num">—</span>' : `${num(n)}${u}`);
  const SRC = new URLSearchParams(location.search).get("src") || "status-gen3.sample.json";
  // 에이전트 파일은 영어. 한국어가 있으면 먼저, 원문은 접어서. 못 옮긴 줄은 원문 그대로(지어낸 번역 없음).
  const bi = (x, cls = "") => {
    const by = x.ko_by === "model" ? '<span class="tr" title="모델이 옮긴 문장">옮김</span>' : "";
    if (x.ko) return `<p class="${cls}">${esc(x.ko)}${by}</p><details class="orig"><summary>영어 원문</summary><p lang="en">${esc(x.en)}</p></details>`;
    return `<p class="${cls}" lang="en">${esc(x.en)}</p>${x.wait ? '<p class="tr-wait">아직 옮기지 못해 원문 그대로 보여요</p>' : ""}`;
  };
  const hhmm = (t) => `${String(t.getHours()).padStart(2, "0")}:${String(t.getMinutes()).padStart(2, "0")}`;

  fetch(SRC, { cache: "no-store" })
    .then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(render)
    .catch((e) => {
      $("failed").hidden = false;
      $("failed").textContent = `현황 자료를 읽지 못했어요 (${e.message}). 가게는 이 화면과 상관없이 돌아가요. 잠시 뒤 새로 고쳐 보세요.`;
      document.querySelectorAll("main > section, main > .toc").forEach((s) => (s.hidden = true));
    });

  function render(d) {
    if (d.sample) { $("sample").hidden = false; $("sampletext").textContent = d.sample_note; }
    const at = new Date(d.generated_at);
    $("asof").innerHTML = `<span class="num">${at.getMonth() + 1}/${at.getDate()} ${hhmm(at)}</span> 기준`;

    // 지금
    const p = d.pulse, ls = p.last_settle, t = new Date(ls.at);
    $("pulse").innerHTML = `
      <div class="row"><dt>판매</dt><dd><span class="big">${p.can_sell ? "팔 수 있어요" : "지금은 팔지 못해요"}</span>
        ${p.can_sell ? "" : ' <span class="tag stop">판매 멈춤</span>'}<div class="sub">${esc(p.can_sell_why)}</div></dd></div>
      <div class="row"><dt>마지막 정산</dt><dd><span class="big num">${t.getMonth() + 1}/${t.getDate()} ${hhmm(t)}</span>
        <div class="sub">${num(ls.hours_ago)}시간 전, ${num(ls.credits)} credits, ${esc(ls.item)}</div></dd></div>
      ${p.wallet ? `<div class="row"><dt>지갑과 순위</dt><dd><span class="big"><span class="num">${p.wallet.tokrw.toLocaleString("ko-KR")}</span> tOKRW</span>
        <div class="sub">시작 ${fmt(p.wallet.start)}에서 <span class="num">${(p.wallet.tokrw - p.wallet.start < 0 ? "−" : "+") + Math.abs(p.wallet.tokrw - p.wallet.start).toLocaleString("ko-KR")}</span>. 순위 ${num(p.rank.rank)} / ${fmt(p.rank.of)}</div></dd></div>` : ""}
      <div class="row"><dt>스스로 멈춤</dt><dd><span class="big">결제서 0장 ${num(p.no_checkout_hours)}시간</span>
        <div class="sub">가장 오래 묶인 유닛 ${num(p.longest_hold_hours)}시간. 주인에게만 알리고 에이전트에게는 넛지하지 않아요</div></dd></div>`;

    // 지키는 것
    $("purpose").innerHTML = esc(d.purpose).replace("다시 찾는 가게", "<mark>다시 찾는 가게</mark>").replace("끝까지 완주", "<mark>끝까지 완주</mark>");
    $("principles").innerHTML = d.principles.map((x, i) =>
      `<li><span class="i" aria-hidden="true">${"①②③④⑤"[i]}</span><span><b>${esc(x.k)}</b>${esc(x.t)}</span></li>`).join("");
    $("never").innerHTML = d.never.map((x) => `<li>${esc(x)}</li>`).join("");
    const g = d.goal;
    const frozen = /확정 전/.test(g.frozen_since) ? `얼리기 ${esc(g.frozen_since)}` : `${esc(g.frozen_since)}부터 얼림`;
    $("goalline").innerHTML = `<span>goal ${num(g.chars)} / ${num(g.limit)}자${g.chars > g.limit ? " (한도 넘음)" : ""}</span><span>이번 주 개정 ${g.revisions_week == null ? "—" : num(g.revisions_week) + "회"}</span>
      <span>${frozen}</span><span class="was">2세대는 ${esc(g.gen2)}</span>`;

    // 구조: 메모리
    $("layers").innerHTML = d.memory.map((m) => {
      const pct = m.limit ? Math.min(100, Math.round((m.size / m.limit) * 100)) : null;
      const meter = m.limit ? `<div class="meter" role="img" aria-label="한도 ${fmt(m.limit)}${esc(m.unit)} 중 ${fmt(m.size)}"><i style="width:${pct}%"></i></div>` : "";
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
        `<li><span class="sk-kind">${esc(s.ko_kind)}</span>${bi(s, "slot-v")}<span class="ev">근거 <code>${esc(s.ev)}</code></span></li>`).join("")}</ul></div>`);
    }
    $("sum-mem").innerHTML = `요약 ${num(w.size)} / ${fmt(w.limit)}자, 활성 도구 ${num(pr.size)} / ${fmt(pr.limit)}`;

    $("cycle").innerHTML = d.cycles.map((c) => `<li>
        <span class="when">${esc(c.when)}</span><span class="who">${esc(c.who)}</span>
        <p>${esc(c.what)}</p>
        <div class="foot"><span class="tag">승인: ${esc(c.approval)}</span><span>마지막 ${esc(c.last)}</span>${c.next ? `<span>다음 ${esc(c.next)}</span>` : ""}</div>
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

    const s = d.supervisor;
    $("sup").innerHTML = [["경보 경로", s.alert_paths, "길"], ["새 종류로 깨움", s.woke_new_kind, "회"], ["지시", s.directives, "건"], ["넛지", s.nudges, "회 (보류)"]]
      .map(([k, v, u]) => `<div><dt>${k}</dt><dd>${withUnit(v, u)}</dd></div>`).join("");
    $("sup-gen2").textContent = "2세대는 " + s.gen2;
    $("sum-sup").innerHTML = `지시 ${num(s.directives)}건, 넛지 ${num(s.nudges)}회`;

    // 2→3: 장치가 제목, 2세대는 한 줄 이력
    const target = { pulse: "now" };
    const linkName = { pulse: "지금 칸", "check-hold": "홀딩 만료 검사", "check-price": "가격 단위 검사", "mem-procedural": "하는 법 층", v2: "V2 질문" };
    const fold = { "check-hold": "fold-checks", "check-price": "fold-checks", "mem-procedural": "fold-mem" };
    $("fixlist").innerHTML = d.fixes.map((f) => `<li class="fix">
        <p class="g3">${esc(f.gen3)}</p>
        <p class="g2"><span class="lab">2세대</span> ${esc(f.gen2)}. ${esc(f.gen2_why)}</p>
        <div class="now"><span>${esc(f.now_label)}: ${f.now == null ? '<span class="num">—</span>' : `<span class="num big">${esc(f.now)}</span>`}
          <span class="was">(2세대 ${esc(f.gen2_value)})</span></span>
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
    $("since-link").innerHTML = (!lessons.length ? "교훈은 키트의 첫 고정화 뒤부터 생겨요" :
      changes ? `${esc(d.lessons_since)} 교훈: ${esc(changes)}` : `${esc(d.lessons_since)} 바뀐 교훈 없음`) + ' <span aria-hidden="true">›</span>';
    $("lessons").innerHTML = lessons.map((l) => {
      const wv = Math.round(l.belief * 100), pw = l.prev == null ? null : Math.round(l.prev * 100);
      const delta = l.prev == null ? "새로 생김" : l.prev === l.belief ? "그대로" : `지난 읽기 ${l.prev.toFixed(2)}`;
      return `<li class="lesson ${l.state === "빠짐" ? "gone" : ""}">
        <div class="top"><span class="id">${esc(l.id)}</span><span class="st ${stc[l.state] ?? ""}">${esc(l.state)}</span></div>
        ${bi(l)}
        <div class="belief"><span class="bar" aria-hidden="true"><i style="width:${wv}%"></i>${pw == null ? "" : `<b style="left:calc(${pw}% - 1px)"></b>`}</span>
          <span>믿음 ${num(l.belief.toFixed(2))} (${delta}), 근거 ${num(l.ev)}건${l.why ? `, ${esc(l.why)}` : ""}</span></div>
      </li>`;
    }).join("");

    document.querySelectorAll(".orig-all").forEach((b) => b.addEventListener("click", () => {
      const scope = b.closest(".panel, .fold-wrap"), open = b.getAttribute("aria-pressed") !== "true";
      scope.querySelectorAll("details.orig").forEach((x) => (x.open = open));
      b.setAttribute("aria-pressed", String(open)); b.textContent = open ? "영어 원문 모두 접기" : "영어 원문 모두 보기";
    }));

    // 숫자의 흐름: 2세대 점선, 3세대 실선
    const days = d.metrics_days;
    if (d.metrics.some((m) => (m.gen3 || []).some((x) => x != null))) $("mlegend").insertAdjacentHTML("beforeend", ' <span class="key-solid"></span> 3세대');
    $("metrics").innerHTML = d.metrics.map((m) => {
      const pts = m.gen2.map((v, i) => [i, v]).filter(([, v]) => v != null);
      const g3 = (m.gen3 || []).filter((v) => v != null);
      const last = pts.length ? pts[pts.length - 1] : null;
      let chart;
      if (pts.length < 2) {
        chart = `<div class="empty">${pts.length ? `2세대 ${days[last[0]]} 한 번 잼` : "2세대에는 재지 않았어요"}</div>`;
      } else {
        const W = 300, H = 56, pad = 5, max = Math.max(...pts.map((q) => q[1])) || 1;
        const X = (i) => pad + (i * (W - 2 * pad)) / (days.length - 1);
        const Y = (v) => H - pad - (v / max) * (H - 2 * pad);
        const path = pts.map(([i, v], k) => `${k ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join(" ");
        const label = `${m.name}, 2세대 ${days[pts[0][0]]}부터 ${days[last[0]]}까지: ` + pts.map(([i, v]) => `${days[i]} ${fmt(v)}`).join(", ") + ` ${m.unit}`;
        chart = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(label)}">
            <line x1="${pad}" x2="${W - pad}" y1="${H - pad}" y2="${H - pad}" stroke="var(--line)" stroke-width="1" vector-effect="non-scaling-stroke"/>
            <path d="${path}" fill="none" stroke="var(--text-mute)" stroke-width="1.6" stroke-dasharray="5 4" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>
          </svg>
          <div class="axis" aria-hidden="true"><span>${days[pts[0][0]]}</span><span>최고 ${fmt(max)}</span><span>${days[last[0]]}</span></div>`;
      }
      const now = g3.length ? `${num(g3[g3.length - 1])} ${esc(m.unit)}` : `<span class="pending">3세대 —</span>`;
      return `<div class="metric">
          <div class="hd"><span class="nm">${esc(m.name)}</span><span class="last">${now}</span></div>
          ${chart}
          <p class="why">${esc(m.why)}</p>
          <p class="note">${last ? `2세대 마지막 ${fmt(last[1])} ${esc(m.unit)}` : ""}${m.note ? `${last ? ". " : ""}${esc(m.note)}` : ""}</p>
        </div>`;
    }).join("");

    // V2: 능력마다 tbody
    const v = d.v2;
    const mark = (x) => (x == null ? ["·", "아직 안 잼"] : x === 1 ? ["●", "기억함"] : x === 0.5 ? ["◐", "일부"] : ["○", "놓침"]);
    const sum = (k) => v.abilities.reduce((a, ab) => a + ab.q.reduce((b, q) => b + (q[k] ?? 0), 0), 0);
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
      <tfoot><tr><th scope="row">기억한 질문</th><td class="m num">${fmt(sum(2))}</td><td class="m num">${any ? fmt(sum(3)) : "—"}</td></tr></tfoot>`;

    const h = location.hash.slice(1); if (/^fold-/.test(h) && $(h)) { $(h).open = true; $(h).scrollIntoView(); }

    // 출처
    const rows = [
      ["지금", p.source, d.sample ? "표본" : "실제"],
      ["키트 검사", d.checks_source + " (" + d.checks.flatMap((c) => c.keys).join(", ") + ")", d.sample ? "표본, #68 형식" : "실제"],
      ["숫자의 흐름", d.metrics_source, d.sample ? "2세대 값만, #70 전" : "실제"],
      ["교훈", d.lessons_source, d.sample ? "표본, 형식 가정" : "실제"],
      ["V2", v.source, "기준선 실제"],
    ];
    $("sources").insertAdjacentHTML("beforeend", `<thead><tr><th scope="col">칸</th><th scope="col">자료</th><th scope="col">지금 값</th></tr></thead><tbody>` +
      rows.map((r) => `<tr><td>${esc(r[0])}</td><td><code>${esc(r[1])}</code></td><td>${esc(r[2])}</td></tr>`).join("") + "</tbody>");
    $("sum-src").textContent = d.sample ? "표본이 섞여 있어요" : "모두 실제 값";
    if (d.translate_note) $("sources").insertAdjacentHTML("afterend", `<p class="was">${esc(d.translate_note)}</p>`);
    if (d.lessons_note) $("sources").insertAdjacentHTML("afterend", `<p class="was">${esc(d.lessons_note)}</p>`);
  }
})();

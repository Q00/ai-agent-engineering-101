// 12/09 (owner: "전부 다 하지"; 12/02 "개발용 탭이 하나 더"): 운영 탭 (was 개발 until the 12/09 review). Owner login (.kit/owner.key), the switches
// (flags-ui.js), drain restart, A/B switchback, the agent's experiment, by-flag comparison, reset, and the change log.
// Reads work for anyone the app lets in; writes need the owner session (the server checks; buttons only follow it).
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const { esc, when } = window.FlagsUI;
  const sess = FlagsUI.sess;
  let flags = null, flagsUI = null, ops = null;

  const msg = (id, t) => { $(id).textContent = t; };
  const ownerOnly = () => document.querySelectorAll(".owner-only").forEach((b) => { b.disabled = !sess.owner; });

  async function who() {
    await FlagsUI.session();
    const locked = sess.locked_until ? ` 틀린 코드가 많아 ${Math.ceil((sess.locked_until * 1000 - Date.now()) / 60000)}분 동안 잠겼어요.` : "";
    if (!sess.dev_ok) {
      msg("who-text", "퀵 터널로 열린 앱이라 운영 탭은 읽기만 돼요.");
      $("login-form").hidden = true; $("logout").hidden = true;
    } else if (sess.owner) {
      msg("who-text", `주인으로 로그인했어요. ${when(sess.expires)}까지 유지돼요.`);
      $("login-form").hidden = true; $("logout").hidden = false;
    } else {
      msg("who-text", "지금 값은 누구나 볼 수 있어요. 바꾸려면 주인 코드로 로그인해요. 접속 코드와는 다른 코드예요." + locked);
      $("login-form").hidden = !!document.body.classList.contains("view-only"); $("logout").hidden = true;
    }
    ownerOnly();
  }

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    msg("login-msg", "확인하는 중…");
    const { ok, j } = await FlagsUI.login($("owner-key").value.trim());
    $("owner-key").value = "";
    msg("login-msg", ok ? "로그인했어요." : j.error || "로그인하지 못했어요.");
    await who(); flagsUI?.load(); loadOps();
  });
  $("logout").addEventListener("click", async () => { await FlagsUI.logout(); await who(); flagsUI?.load(); msg("login-msg", "로그아웃했어요."); });

  // --- 재시작 (drain)
  function drawDrain(d) {
    const st = d.drain;
    if (!st) { $("drain-state").innerHTML = "<div><dt>상태</dt><dd>이 키트에는 재시작 기능이 없어요(키트 재시작 뒤 생겨요)</dd></div>"; return; }
    const rows = [["상태", st.active ? `기다리는 중 (${when(st.since)}부터)${st.reset ? ", 초기화 포함" : ""}` : "평소대로 영업 중"]];
    if (st.active) {
      rows.push(["답을 기다리는 메시지", `${st.waiting.length}개`], ["에이전트 실행 중", st.mind_running ? "예" : "아니오"], ["핸들러 실행 중", `${st.handlers_running}개`]);
    }
    if (st.last) rows.push(["지난 재시작", `${when(st.last.ended)} · 기다림 ${st.last.drain_s}초` + (st.last.gap_s != null ? ` · 공백 ${st.last.gap_s}초` : "") + (st.last.moved ? ` · 초기화 ${st.last.moved.length}개 옮김` : "")]);
    $("drain-state").innerHTML = rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("");
    $("restart-go").hidden = st.active; $("restart-force").hidden = !st.active; $("restart-cancel").hidden = !st.active;
    $("deploy").innerHTML = (d.deploy || []).slice().reverse().map((r) => `<li><span class="num">${when(r.ts)}</span> ${esc({ drained: "drain 끝", started: "키트 시작", reset: "초기화" }[r.event] || r.event)}${r.drain_s != null ? ` · 기다림 ${r.drain_s}초` : ""}${r.gap_s != null ? ` · 공백 ${r.gap_s}초` : ""}${r.forced ? " · 기다리지 않음" : ""}${r.kit_sha ? ` · <span class="num">${esc(r.kit_sha)}</span>` : ""}</li>`).join("") || "<li>아직 없어요</li>";
  }
  async function restart(body, label) {
    msg("restart-msg", `${label} 요청하는 중…`);
    const { ok, j } = await FlagsUI.post("/api/dev/restart", body);
    msg("restart-msg", ok ? (body.cancel ? "재시작을 취소했어요." : "요청했어요. 대화가 비면 키트가 꺼졌다가 30초쯤 뒤 다시 켜져요. 그동안 이 화면이 잠깐 끊겨요.") : `하지 못했어요: ${j.error}`);
    loadOps();
  }
  $("restart-go").addEventListener("click", () => restart({ why: $("restart-why").value }, "재시작"));
  $("restart-force").addEventListener("click", () => {
    if (confirm("기다리는 대화가 있어도 지금 재시작할까요? 그 손님은 오류를 받을 수 있어요.")) restart({ why: $("restart-why").value, force: true }, "강제 재시작");
  });
  $("restart-cancel").addEventListener("click", () => restart({ cancel: true }, "취소"));

  // --- A/B 교대
  function drawSwitchback(d) {
    const p = d.switchback?.plan;
    $("sb-now").textContent = p ? `지금 교대 중: ${FlagsUI.label(p.flag)} ${p.values.map((v) => JSON.stringify(v)).join(" ↔ ")}, ${p.hours}시간마다, ${when(p.until)}까지` : (d.switchback?.last ? `지난 교대: ${FlagsUI.label(d.switchback.last.flag)} (${when(d.switchback.last.ended)} 끝)` : "교대 중인 스위치가 없어요.");
    $("sb-stop").hidden = !p;
  }
  $("sb-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const raw = $("sb-values").value.split(",").map((x) => x.trim()).filter(Boolean);
    const f = (flags?.flags || []).find((x) => x.name === $("sb-flag").value);
    const values = raw.map((v) => (f?.kind === "bool" ? v === "true" || v === "켜짐" || v === "on" : f?.kind === "int" || f?.kind === "float" ? Number(v) : v));
    const { ok, j } = await FlagsUI.post("/api/dev/switchback", { flag: $("sb-flag").value, values, hours: Number($("sb-hours").value), total_hours: Number($("sb-total").value), why: $("sb-why").value });
    msg("sb-msg", ok ? "교대를 시작했어요." : `시작하지 못했어요: ${j.error}`);
    loadOps(); flagsUI?.load();
  });
  $("sb-stop").addEventListener("click", async () => {
    const { ok, j } = await FlagsUI.post("/api/dev/switchback", { stop: true });
    msg("sb-msg", ok ? "교대를 멈추고 첫 값으로 돌렸어요." : `멈추지 못했어요: ${j.error}`);
    loadOps(); flagsUI?.load();
  });
  $("sb-flag").addEventListener("change", () => {
    const f = (flags?.flags || []).find((x) => x.name === $("sb-flag").value);
    $("sb-values").placeholder = f?.kind === "bool" ? "true,false" : f?.choices ? f.choices.join(",") : "값1,값2";
  });

  // --- 에이전트 실험
  function drawExperiment(d) {
    const ex = d.experiment || {};
    const on = (flags?.flags || []).find((f) => f.name === "exp.enabled")?.value;
    const st = ex.state;
    let h = `<p class="dev-now">나누기 스위치: ${on ? "켜짐" : "꺼짐"}.</p>`;
    if (ex.error) h += `<p class="dev-now">experiments.json을 읽지 못했어요: <span lang="en">${esc(ex.error)}</span></p>`;
    h += ex.declared ? `<p class="dev-now">에이전트가 선언한 실험: <b>${esc(ex.declared.name)}</b> · 후보 ${Object.entries(ex.declared.arms).map(([k, v]) => `${esc(k)}=${esc(JSON.stringify(v))}`).join(", ")} · ${ex.declared.hours}시간${ex.declared.why ? ` · <span lang="en">${esc(ex.declared.why)}</span>` : ""}</p>` : `<p class="dev-now">에이전트가 선언한 실험이 없어요.</p>`;
    if (st) h += `<p class="dev-now">${st.closed ? `닫힘 ${when(st.closed)}` : `진행 중, ${when(st.until)}까지`} · 시작 ${when(st.start)}</p><button type="button" class="dev-btn" id="exp-cmp">후보별 숫자 보기</button><div id="exp-out" class="dev-table-wrap"></div>`;
    $("exp-box").innerHTML = h;
    $("exp-cmp")?.addEventListener("click", async () => {
      $("exp-out").textContent = "세는 중…(원장을 읽어 몇 초 걸려요)";
      const r = await fetch("/api/dev/compare?flag=exp", { cache: "no-store" }).then((x) => x.json()).catch((e) => ({ error: e.message }));
      const e = r.experiment;
      if (!e) { $("exp-out").textContent = r.error || "숫자가 없어요"; return; }
      $("exp-out").innerHTML = `<table class="dev-table"><thead><tr><th>후보</th><th>손님</th><th>메시지</th><th>결제서 실림</th><th>정산</th><th>credits</th><th>재방문</th></tr></thead><tbody>${Object.entries(e.by_arm).map(([k, g]) => `<tr><th>${esc(k)}</th><td>${g.customers || 0}</td><td>${g.messages || 0}</td><td>${g.with_checkout || 0}</td><td>${g.settles || 0}</td><td>${(g.credits || 0).toLocaleString("ko-KR")}</td><td>${g.repeat || 0}</td></tr>`).join("")}</tbody></table>${e.note ? `<p class="howto">${esc(e.note)}</p>` : ""}`;
    });
  }

  // --- 구간 비교
  $("cmp-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("cmp-out").textContent = "세는 중…(원장을 읽어 몇 초 걸려요)";
    const r = await fetch(`/api/dev/compare?flag=${encodeURIComponent($("cmp-flag").value)}&days=${Number($("cmp-days").value) || 3}`, { cache: "no-store" }).then((x) => x.json()).catch((err) => ({ error: err.message }));
    const b = r.by_flag;
    if (!b) { $("cmp-out").textContent = `보지 못했어요: ${r.error || "응답 없음"}`; return; }
    $("cmp-out").innerHTML = `<table class="dev-table"><thead><tr><th>값</th><th>구간</th><th>시간</th><th>정산</th><th>시간당</th><th>판매 가능</th><th>결제서 실림</th><th>만료 원가/일</th></tr></thead><tbody>${Object.entries(b.by_value).map(([k, g]) => `<tr><th>${esc(k)}</th><td>${g.spans}</td><td>${g.hours}</td><td>${g.settles}</td><td>${g.settles_per_h}</td><td>${g.sellable_pct}%</td><td>${g.intent_with_checkout}/${g.intent}</td><td>${(g.expired_cost_per_day || 0).toLocaleString("ko-KR")}</td></tr>`).join("")}</tbody></table>`;
  });

  // --- 초기화
  function drawReset(d) {
    const r = d.reset || {};
    const kb = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + "MB" : Math.max(1, Math.round(n / 1e3)) + "KB");
    $("reset-items").innerHTML = (r.items || []).map((x) => `<li><span lang="en">${esc(x.path)}</span> · ${x.kind === "folder" ? `파일 ${x.files}개, ` : ""}${kb(x.bytes)}</li>`).join("") || "<li>옮길 것이 없어요</li>";
    $("reset-stays").innerHTML = (r.stays || []).map((x) => `<li>${esc(x)}</li>`).join("");
  }
  $("reset-go").addEventListener("click", async () => {
    if ($("reset-confirm").value.trim() !== "초기화") { msg("reset-msg", "확인 칸에 '초기화'라고 적어 주세요."); return; }
    if (!confirm("에이전트의 메모·교훈·도구를 .kit/archive/로 옮기고 키트를 다시 켤까요? 에이전트는 빈 상태에서 다시 시작해요.")) return;
    const { ok, j } = await FlagsUI.post("/api/dev/reset", { confirm: "초기화", why: $("reset-why").value });
    msg("reset-msg", ok ? "요청했어요. 대화가 비면 옮기고 다시 켜요." : `하지 못했어요: ${j.error}`);
    $("reset-confirm").value = "";
    loadOps();
  });

  // --- 변경 이력
  async function loadHistory() {
    const r = await fetch("/api/dev/history?n=60", { cache: "no-store" }).then((x) => x.json()).catch(() => ({ rows: [] }));
    const fmt = (v) => (v === true ? "켜짐" : v === false ? "꺼짐" : v == null ? "—" : JSON.stringify(v));
    $("history").innerHTML = (r.rows || []).slice().reverse().map((x) => {
      let t;
      if (x._file === "flag") t = `${esc(FlagsUI.label(x.flag))}: ${esc(fmt(x.from))} → ${esc(fmt(x.to))} <small>(${esc(x.source)})</small>`;
      else if (x._file === "owner") t = `주인: ${esc({ flag: "스위치", restart: "재시작 요청", "restart-cancel": "재시작 취소", reset: "초기화 요청", switchback: "교대 시작", "switchback-stop": "교대 멈춤" }[x.action] || x.action)}${x.flag ? ` ${esc(FlagsUI.label(x.flag))}` : ""}${x.why ? ` — ${esc(x.why)}` : ""}`;
      else t = `배포: ${esc({ drained: "drain 끝", started: "키트 시작", reset: "초기화" }[x.event] || x.event)}`;
      return `<li><span class="num">${when(x.ts)}</span> ${t}</li>`;
    }).join("") || "<li>아직 없어요</li>";
  }

  async function loadOps() {
    try {
      const r = await fetch("/api/dev/ops", { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      ops = await r.json();
      drawDrain(ops); drawSwitchback(ops); drawExperiment(ops); drawReset(ops);
      window.appHeader?.set("on", Date.now() / 1000);
      ownerOnly();
    } catch (e) {
      window.appHeader?.set("off");
      $("drain-state").innerHTML = `<div><dt>상태</dt><dd>키트에 닿지 않아요(${esc(e.message)}). 재시작 중이면 30초쯤 뒤 돌아와요.</dd></div>`;
    }
    loadHistory();
  }

  async function loadFlagsList() {
    try { flags = await fetch("/api/flags", { cache: "no-store" }).then((r) => r.json()); } catch (e) { return; }
    const hot = flags.flags.filter((f) => f.hot && !f.pinned && f.name !== "consolidate.compare");
    const opts = (list) => list.map((f) => `<option value="${esc(f.name)}">${esc(FlagsUI.label(f.name))}</option>`).join("");
    if (!$("sb-flag").options.length) $("sb-flag").innerHTML = opts(hot.filter((f) => f.kind === "bool" || f.choices || f.kind === "int" || f.kind === "float"));
    if (!$("cmp-flag").options.length) $("cmp-flag").innerHTML = opts(flags.flags);
    $("sb-flag").dispatchEvent(new Event("change"));
  }

  document.addEventListener("viewonly", () => who());   // shell.js learns an ally's view-only code after load
  (async () => {
    await who();
    flagsUI = FlagsUI.mount($("flags-box"), { why: true, onSummary: (t) => { $("sum-sw").textContent = t; } });
    await loadFlagsList();
    loadOps();
    setInterval(() => { if (!$("main").contains(document.activeElement) || document.activeElement === $("main")) { loadOps(); flagsUI.load(); } }, 15000);
  })();
})();

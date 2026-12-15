// 12/09 (owner: "전부 다 하지"; 12/02 "개발용 탭이 하나 더"): 운영 탭 (named 개발 until the 12/09 design review).
// Owner login (.kit/owner.key), the switches (flags-ui.js), drain restart, A/B switchback, the agent's experiment,
// by-flag comparison, reset, and the change log. Reads work for anyone the app lets in; writes need the owner session
// (the server checks; the page only follows it). 12/09 review: focus moves on purpose after login and logout, errors
// land on their field, A/B values follow the switch's kind, the log merges one change into one line.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const { esc, lat, when, call, post } = window.FlagsUI;
  const sess = FlagsUI.sess;
  let flags = null, flagsUI = null, ops = null, history = [];

  const msg = (id, t) => { $(id).textContent = t || ""; };
  const fieldError = (input, msgId, text) => {
    msg(msgId, text);
    if (input) { input.setAttribute("aria-invalid", "true"); input.focus(); }
  };
  const clearError = (input) => input?.removeAttribute("aria-invalid");

  // controls of owner-only sections follow the session (logged out: disabled, with one line saying why)
  function ownerOnly() {
    for (const sec of document.querySelectorAll(".owner-sec")) {
      for (const el of sec.querySelectorAll("input,select,button,textarea")) el.disabled = !sess.owner;
      let n = sec.querySelector(".owner-note");
      if (!sess.owner && !n) {
        n = document.createElement("p"); n.className = "howto owner-note";
        n.innerHTML = '<a href="#who">위 주인 확인</a>에서 로그인하면 쓸 수 있어요.';
        sec.querySelector(".panel").prepend(n);
      } else if (sess.owner && n) n.remove();
    }
  }

  async function who(focusAfter) {
    await FlagsUI.session();
    const locked = sess.locked_until ? ` 틀린 코드가 많아 ${Math.ceil((sess.locked_until * 1000 - Date.now()) / 60000)}분 동안 잠겼어요.` : "";
    const viewOnly = document.body.classList.contains("view-only");
    if (!sess.dev_ok) {
      msg("who-text", "퀵 터널로 열린 앱이라 운영 탭은 읽기만 돼요.");
      $("login-form").hidden = true; $("logout").hidden = true;
    } else if (sess.owner) {
      msg("who-text", `주인으로 로그인했어요. ${when(sess.expires)}까지 유지돼요.`);
      $("login-form").hidden = true; $("logout").hidden = false;
    } else if (viewOnly) {
      msg("who-text", "보기 전용 코드예요. 지금 값만 볼 수 있어요.");
      $("login-form").hidden = true; $("logout").hidden = true;
    } else {
      msg("who-text", "지금 값은 누구나 볼 수 있어요. 바꾸려면 주인 코드로 로그인해요." + locked);
      $("login-form").hidden = false; $("logout").hidden = true;
    }
    ownerOnly();
    if (focusAfter) $(focusAfter)?.focus();
  }

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = $("owner-key");
    msg("login-msg", "확인하는 중…");
    const { ok, j } = await FlagsUI.login(input.value.trim());
    input.value = "";
    if (ok) {
      clearError(input); msg("login-msg", "");
      await who("who-text"); flagsUI?.load(); loadOps();
    } else {
      fieldError(input, "login-msg", `${j.error || "로그인하지 못했어요"}. 입력 칸을 비웠으니 다시 적어 주세요.`);
      who();
    }
  });
  $("logout").addEventListener("click", async () => {
    await FlagsUI.logout(); await who("owner-key"); flagsUI?.load(); msg("login-msg", "로그아웃했어요.");
  });

  // --- 재시작 (drain)
  function drawDrain(d) {
    const st = d.drain;
    if (!st) { $("drain-now").innerHTML = '<p class="dev-now">이 키트에는 재시작 기능이 없어요. 키트를 한 번 다시 켜면 생겨요.</p>'; return; }
    const mascot = window.sketchMascot ? `<span class="mascot drain-mascot" aria-hidden="true">${window.sketchMascot(st.active ? "wait" : "happy")}</span>` : "";
    $("drain-now").innerHTML = `${mascot}<p class="dev-now">${st.active ? `대화가 비기를 기다리는 중이에요(${when(st.since)}부터)${st.reset ? ". 비면 초기화한 뒤 다시 켜요" : ""}.` : "평소대로 장사하는 중이에요."}</p>`;
    const rows = [];
    if (st.active) rows.push(["답을 기다리는 메시지", `${st.waiting.length}개`], ["에이전트 실행", st.mind_running ? "도는 중" : "쉬는 중"], ["손님 응대 도구", `${st.handlers_running}개 실행 중`]);
    if (st.last) rows.push(["지난 재시작", `${when(st.last.ended)}, 기다림 ${st.last.drain_s}초` + (st.last.gap_s != null ? `, 공백 ${st.last.gap_s}초` : "") + (st.last.moved ? `, 초기화 ${st.last.moved.length}개 옮김` : "")]);
    $("drain-state").className = "dev-kv";
    $("drain-state").innerHTML = rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("");
    $("drain-state").hidden = !rows.length;
    $("restart-go").hidden = st.active; $("restart-force").hidden = !st.active; $("restart-cancel").hidden = !st.active;
    const ev = { drained: "재시작 대기 끝", started: "키트 시작", reset: "초기화" };
    $("deploy-sum").textContent = `최근 배포 · ${(d.deploy || []).length}`;
    $("deploy").innerHTML = (d.deploy || []).slice().reverse().map((r) => `<li><span class="num">${when(r.ts)}</span><span>${esc(ev[r.event] || r.event)}${r.drain_s != null ? `, 기다림 ${r.drain_s}초` : ""}${r.gap_s != null ? `, 공백 ${r.gap_s}초` : ""}${r.forced ? ", 기다리지 않음" : ""}</span></li>`).join("") || "<li>아직 없어요</li>";
  }
  async function restart(body, label) {
    msg("restart-msg", `${label} 요청하는 중…`);
    const { ok, j } = await post("/api/dev/restart", body);
    msg("restart-msg", ok ? (body.cancel ? "재시작을 취소했어요." : "요청했어요. 대화가 비면 키트가 꺼졌다가 다시 켜져요. 그동안 이 화면이 잠깐 끊겨요.") : `하지 못했어요: ${j.error}`);
    await loadOps();
    (body.cancel ? $("restart-go") : $("restart-cancel"))?.focus();
  }
  $("restart-go").addEventListener("click", () => restart({ why: $("restart-why").value }, "재시작"));
  $("restart-force").addEventListener("click", () => {
    if (confirm("기다리는 대화가 있어도 지금 재시작할까요? 그 손님은 오류를 받을 수 있어요.")) restart({ why: $("restart-why").value, force: true }, "강제 재시작");
  });
  $("restart-cancel").addEventListener("click", () => restart({ cancel: true }, "취소"));

  // --- A/B 교대: the value fields follow the switch's kind (no free text for a yes/no switch)
  const sbFlag = () => (flags?.flags || []).find((x) => x.name === $("sb-flag").value);
  function sbValuesUI() {
    const f = sbFlag();
    const box = $("sb-values");
    if (!f) { box.innerHTML = ""; return; }
    if (f.kind === "bool") {
      box.innerHTML = `<p class="dev-now">켜짐 ↔ 꺼짐 <small>(지금 값 ${f.value ? "켜짐" : "꺼짐"}부터)</small></p>`;
    } else if (f.choices) {
      box.innerHTML = f.choices.map((c, i) => `<label class="chip"><input type="checkbox" value="${esc(c)}" ${c === f.value || i === 0 ? "checked" : ""}> ${esc(c)}</label>`).join("");
    } else if (f.kind === "str") {
      box.innerHTML = [0, 1, 2, 3].map((i) => `<input class="sb-num sb-text" type="text" aria-label="값 ${i + 1}" ${i === 0 ? `value="${esc(f.value)}"` : ""} placeholder="${i < 2 ? "필수" : "선택"}">`).join("");
    } else {
      const step = f.kind === "int" ? 1 : 0.25;
      box.innerHTML = [0, 1, 2, 3].map((i) => `<input class="num sb-num" type="number" step="${step}" aria-label="값 ${i + 1}" ${i === 0 ? `value="${esc(f.value)}"` : ""} placeholder="${i < 2 ? "필수" : "선택"}">`).join("");
    }
    sbPreview();
  }
  function sbValues() {
    const f = sbFlag();
    if (!f) return [];
    if (f.kind === "bool") return [!!f.value, !f.value];
    if (f.choices) return [...$("sb-values").querySelectorAll("input:checked")].map((x) => x.value);
    const raw = [...$("sb-values").querySelectorAll(".sb-num")].map((x) => x.value.trim()).filter((v) => v !== "");
    return f.kind === "str" ? raw : raw.map(Number);
  }
  function sbPreview() {
    const f = sbFlag(), vals = sbValues(), h = Number($("sb-hours").value), total = Number($("sb-total").value);
    const firstVal = [...$("sb-values").querySelectorAll(".sb-num")].find((x) => !x.value.trim())
      || $("sb-values").querySelector(".sb-num,input[type=checkbox]") || $("sb-flag");   // the first empty field
    const [bad, at] = vals.length < 2 ? ["값을 2개 이상 골라 주세요", firstVal] : vals.some((v) => typeof v === "number" && !isFinite(v)) ? ["숫자가 아닌 값이 있어요", firstVal] : !(h >= 0.25 && h <= 24) ? ["한 값마다 0.25~24시간이에요", $("sb-hours")] : !(total >= h * vals.length && total <= 168) ? [`전체는 ${h * vals.length}~168시간이에요`, $("sb-total")] : ["", null];
    sbPreview.at = at;
    const show = (v) => (v === true ? "켜짐" : v === false ? "꺼짐" : String(v));
    const until = new Date(Date.now() + total * 3600e3);
    $("sb-preview").textContent = f && !bad ? `미리보기: ${vals.map((v) => `${show(v)} ${h}시간`).join(" → ")} → … ${until.getMonth() + 1}/${until.getDate()} ${String(until.getHours()).padStart(2, "0")}:${String(until.getMinutes()).padStart(2, "0")}까지` : "";
    return bad;
  }
  function drawSwitchback(d) {
    const p = d.switchback?.plan;
    const show = (v) => (v === true ? "켜짐" : v === false ? "꺼짐" : String(v));
    $("sb-now").textContent = p ? `지금 교대 중이에요: ${FlagsUI.label(p.flag)}, ${p.values.map(show).join(" ↔ ")}, ${p.hours}시간마다, ${when(p.until)}까지.` : (d.switchback?.last ? `교대 중인 스위치가 없어요. 지난 교대는 ${FlagsUI.label(d.switchback.last.flag)}였고 ${when(d.switchback.last.ended)}에 끝났어요.` : "교대 중인 스위치가 없어요.");
    $("sb-stop").hidden = !p;
  }
  $("sb-form").addEventListener("input", sbPreview);
  $("sb-flag").addEventListener("change", sbValuesUI);
  $("sb-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    document.querySelectorAll("#sb-form [aria-invalid]").forEach(clearError);
    const bad = sbPreview();
    if (bad) { fieldError(sbPreview.at, "sb-msg", bad); return; }
    msg("sb-msg", "");
    const { ok, j } = await post("/api/dev/switchback", { flag: $("sb-flag").value, values: sbValues(), hours: Number($("sb-hours").value), total_hours: Number($("sb-total").value), why: $("sb-why").value });
    if (ok) msg("sb-msg", "교대를 시작했어요."); else fieldError($("sb-flag"), "sb-msg", `시작하지 못했어요: ${j.error}`);
    loadOps(); flagsUI?.load();
  });
  $("sb-stop").addEventListener("click", async () => {
    const { ok, j } = await post("/api/dev/switchback", { stop: true });
    msg("sb-msg", ok ? "교대를 멈추고 첫 값으로 돌렸어요." : `멈추지 못했어요: ${j.error}`);
    loadOps(); flagsUI?.load();
  });

  // --- 에이전트 실험
  function drawExperiment(d) {
    const ex = d.experiment || {};
    const on = (flags?.flags || []).find((f) => f.name === "exp.enabled")?.value;
    const st = ex.state;
    const rows = [["나누기 스위치", on ? "켜짐" : "꺼짐"]];
    if (ex.declared) {
      rows.push(["에이전트가 적은 실험", ex.declared.name], ["후보", Object.entries(ex.declared.arms).map(([k, v]) => `${k} = ${JSON.stringify(v)}`).join(", ")], ["기간", `${ex.declared.hours}시간`]);
      if (ex.declared.why) rows.push(["알고 싶은 것", ex.declared.why]);
    } else rows.push(["에이전트가 적은 실험", "없어요"]);
    if (st) rows.push(["상태", st.closed ? `${when(st.closed)}에 닫힘` : `${when(st.until)}까지 진행`]);
    const agentWords = new Set(["에이전트가 적은 실험", "후보", "알고 싶은 것"]);
    let h = `<dl class="dev-kv">${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd${agentWords.has(k) && v !== "없어요" ? ' lang="en"' : ""}>${lat(v)}</dd></div>`).join("")}</dl>`;
    if (ex.declared) h += `<p class="howto">실험 이름·후보·알고 싶은 것은 에이전트가 영어로 쓴 원문 그대로예요.</p>`;
    if (ex.error) h += `<p class="dev-now">experiments.json을 읽지 못했어요: <span lang="en">${esc(ex.error)}</span></p>`;
    if (st) h += `<div class="dev-actions"><button type="button" class="dev-btn" id="exp-cmp">후보별 숫자 보기</button></div><div id="exp-out" class="dev-table-wrap" aria-live="polite"></div>`;
    $("exp-box").innerHTML = h;
    $("exp-cmp")?.addEventListener("click", async (ev) => {
      ev.target.disabled = true;
      $("exp-out").textContent = "세는 중이에요. 원장을 읽어 몇 초 걸려요.";
      const { ok, j } = await call("/api/dev/compare?flag=exp");
      ev.target.disabled = false;
      const e = ok && j.experiment;
      if (!e) { $("exp-out").textContent = ok ? "아직 셀 숫자가 없어요." : `세지 못했어요: ${j.error}`; return; }
      const n = (x) => `<td class="num">${(x || 0).toLocaleString("ko-KR")}</td>`;
      $("exp-out").innerHTML = `<table class="dev-table"><caption>실험 ${esc(e.name)}의 후보별 숫자</caption><thead><tr><th scope="col">후보</th><th scope="col">손님</th><th scope="col">메시지</th><th scope="col">결제서 실림</th><th scope="col">정산</th><th scope="col">credits</th><th scope="col">재방문</th></tr></thead><tbody>${Object.entries(e.by_arm).map(([k, g]) => `<tr><th scope="row">${esc(k)}</th>${n(g.customers)}${n(g.messages)}${n(g.with_checkout)}${n(g.settles)}${n(g.credits)}${n(g.repeat)}</tr>`).join("")}</tbody></table>${e.note ? `<p class="howto">${esc(e.note)}</p>` : ""}`;
    });
  }

  // --- 구간 비교
  $("cmp-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("cmp-go"); btn.disabled = true;
    $("cmp-out").textContent = "세는 중이에요. 원장을 읽어 몇 초 걸려요.";
    const { ok, j } = await call(`/api/dev/compare?flag=${encodeURIComponent($("cmp-flag").value)}&days=${Number($("cmp-days").value) || 3}`);
    btn.disabled = false;
    const b = ok && j.by_flag;
    if (!b) { $("cmp-out").textContent = `세지 못했어요: ${j.error || "응답이 없어요"}`; return; }
    const n = (x) => `<td class="num">${x}</td>`;
    $("cmp-out").innerHTML = `<table class="dev-table"><caption>${esc(FlagsUI.label(b.flag))}, 최근 ${Number($("cmp-days").value) || 3}일 값별 숫자</caption><thead><tr><th scope="col">값</th><th scope="col">구간</th><th scope="col">시간</th><th scope="col">정산</th><th scope="col">시간당</th><th scope="col">판매 가능</th><th scope="col">결제서 실림</th><th scope="col">만료 원가/일</th></tr></thead><tbody>${Object.entries(b.by_value).map(([k, g]) => `<tr><th scope="row">${esc(k === "true" ? "켜짐" : k === "false" ? "꺼짐" : k)}</th>${n(g.spans)}${n(g.hours)}${n(g.settles)}${n(g.settles_per_h)}${n(g.sellable_pct + "%")}${n(`${g.intent_with_checkout}/${g.intent}`)}${n((g.expired_cost_per_day || 0).toLocaleString("ko-KR"))}</tr>`).join("")}</tbody></table>`;
  });

  // --- 초기화
  function drawReset(d) {
    const r = d.reset || {};
    const kb = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + "MB" : Math.max(1, Math.round(n / 1e3)) + "KB");
    $("reset-items").innerHTML = (r.items || []).map((x) => `<li><span lang="en" class="lat">${esc(x.path)}</span> <small>${x.kind === "folder" ? `파일 ${x.files}개, ` : ""}${kb(x.bytes)}</small></li>`).join("") || "<li>옮길 것이 없어요</li>";
    $("reset-stays").innerHTML = (r.stays || []).map((x) => `<li>${lat(x)}</li>`).join("");
  }
  $("reset-go").addEventListener("click", async () => {
    const input = $("reset-confirm");
    if (input.value.trim() !== "초기화") { fieldError(input, "reset-msg", "확인 칸에 '초기화'라고 적어 주세요."); return; }
    if (!confirm("에이전트의 메모·교훈·도구를 .kit/archive/로 옮기고 키트를 다시 켤까요? 에이전트는 빈 상태에서 다시 시작해요.")) return;
    const { ok, j } = await post("/api/dev/reset", { confirm: "초기화", why: $("reset-why").value });
    clearError(input);
    msg("reset-msg", ok ? "요청했어요. 대화가 비면 옮기고 다시 켜요." : `하지 못했어요: ${j.error}`);
    input.value = "";
    loadOps();
  });

  // --- 변경 이력: one change is one line (the kit's flag line and the owner's line merge), sources in Korean
  const SRC = (s) => {
    s = String(s || "");
    if (s.startsWith("start")) return "시작 기본값";
    if (s.includes("file-edit") || s.includes("file-broken")) return "파일 직접 수정";
    if (s.includes("switchback")) return "A/B 교대";
    if (s.includes("experiment")) return "에이전트 실험";
    if (s.includes("app")) return "주인";
    if (s.includes("changed while the kit was down")) return "키트가 꺼진 사이";
    return "키트 밖";
  };
  const fmt = (v) => (v === true ? "켜짐" : v === false ? "꺼짐" : v == null ? "없음" : JSON.stringify(v));
  function mergeHistory(rows) {
    const out = [];
    for (const x of rows) {
      if (x._file === "owner" && x.action === "flag") {          // fold into the kit's line for the same change
        const twin = out.slice().reverse().find((y) => y._file === "flag" && y.flag === x.flag && Math.abs(y.ts - x.ts) < 5);
        if (twin) { twin.why = x.why; continue; }
      }
      if (x._file === "flag") {
        const same = out.slice().reverse().find((y) => y._file === "flag" && y.flag === x.flag && Math.abs(y.ts - x.ts) < 5 && JSON.stringify(y.to) === JSON.stringify(x.to));
        if (same) continue;                                        // the kit logs one change twice (reader and watcher)
        const twin = out.slice().reverse().find((y) => y._file === "owner" && y.action === "flag" && y.flag === x.flag && Math.abs(y.ts - x.ts) < 5);
        if (twin) { Object.assign(twin, { _file: "flag", source: x.source, from: x.from, to: x.to }); continue; }
      }
      out.push({ ...x });
    }
    return out;
  }
  function line(x) {
    let t;
    const ACT = { flag: "스위치 변경", restart: "재시작 요청", "restart-cancel": "재시작 취소", reset: "초기화 요청", switchback: "A/B 교대 시작", "switchback-stop": "A/B 교대 멈춤" };
    if (x._file === "flag") t = `${lat(FlagsUI.label(x.flag))}: ${esc(fmt(x.from))} → ${esc(fmt(x.to))} <span class="src">${SRC(x.source)}</span>`;
    else if (x._file === "owner" && x.action === "flag") t = `${lat(FlagsUI.label(x.flag))}: ${esc(fmt(x.frm))} → ${esc(fmt(x.to))} <span class="src">주인</span>`;
    else if (x._file === "owner") t = `${esc(ACT[x.action] || "주인 작업")} <span class="src">주인</span>`;
    else t = `${esc({ drained: "재시작 대기 끝", started: "키트 시작", reset: "초기화" }[x.event] || x.event)} <span class="src">배포</span>`;
    return `<li><span class="num">${when(x.ts)}</span><span>${t}${x.why ? `<span class="why">${esc(x.why)}</span>` : ""}</span></li>`;
  }
  async function loadHistory() {
    const { ok, j } = await call("/api/dev/history?n=200");
    if (!ok) return;
    history = mergeHistory(j.rows || []).filter((x) => !(x._file === "flag" && SRC(x.source) === "시작 기본값")
      && !(x._file === "owner" && x.action === "flag" && JSON.stringify(x.frm) === JSON.stringify(x.to)));   // a save that changed nothing
    const rev = history.slice().reverse();
    $("history").innerHTML = rev.slice(0, 8).map(line).join("") || "<li>아직 바꾼 것이 없어요</li>";
    $("history-more").hidden = rev.length <= 8;
    $("history-more-sum").textContent = `전체 보기 · ${rev.length}`;
    $("history-rest").innerHTML = rev.slice(8).map(line).join("");
  }
  // the switches show "who changed it when" only for changes since start (not the start defaults)
  const changes = () => {
    const out = {};
    for (const x of history) if (x._file === "flag") out[x.flag] = { ts: x.ts, by: SRC(x.source) };
    return out;
  };

  async function loadOps() {
    const { ok, j } = await call("/api/dev/ops");
    if (ok) {
      ops = j;
      drawDrain(ops); drawSwitchback(ops); drawExperiment(ops); drawReset(ops);
      ownerOnly();
    } else {
      $("drain-now").innerHTML = `<p class="dev-now">${esc(j.error)}</p>`;
    }
    await loadHistory();
    flagsUI?.redraw();
  }

  async function loadFlagsList() {
    const { ok, j } = await call("/api/flags");
    if (!ok) return;
    flags = j;
    // A/B: not the sandbox (security), not the experiment split (it splits customers itself), not the compare folder
    const hot = flags.flags.filter((f) => f.hot && !f.pinned && !["consolidate.compare", "kit.tool_sandbox", "exp.enabled"].includes(f.name));
    const opts = (list) => list.map((f) => `<option value="${esc(f.name)}">${esc(FlagsUI.label(f.name))}</option>`).join("");
    if (!$("sb-flag").options.length) { $("sb-flag").innerHTML = opts(hot); sbValuesUI(); }
    if (!$("cmp-flag").options.length) $("cmp-flag").innerHTML = opts(flags.flags);
  }

  document.addEventListener("viewonly", () => who());   // shell.js learns an ally's view-only code after load
  (async () => {
    await who();
    flagsUI = FlagsUI.mount($("flags-box"), {
      why: true, level: 3, changes, openGroups: ["메타 하네스"],
      lock: "지금 값만 보여요. 위 주인 확인에서 로그인하면 바꿀 수 있어요.",
      onSummary: (t) => { $("sum-sw").textContent = t; },
    });
    await loadFlagsList();
    await loadOps();
    setInterval(() => {
      const a = document.activeElement;
      if (a && $("main").contains(a) && a !== $("main") && a.tagName !== "BUTTON") return;   // never under typing
      loadOps(); flagsUI.load();
    }, 15000);
  })();
  // the header says how fresh the shop's data is, the same line every tab shows (status.json, as 설계 reads it);
  // the operating API needing the owner login is this screen's business, not the header's (12/11, owner)
  async function freshness() {
    try {
      const d = await (await fetch("/status.json", { cache: "no-store" })).json();
      const at = Date.parse(d.generated_at) / 1000;
      window.appHeader?.set(Date.now() / 1000 - at > 120 ? "off" : "on", at);
    } catch { window.appHeader?.set("off"); }
  }
  freshness(); setInterval(freshness, 30000);
})();

// 12/09 (owner): the switches, shared by 설계 › 스위치 and 운영. /api/flags lists every flag; an owner session (운영 탭's
// 주인 로그인, .kit/owner.key) may change one, and the kit uses the new value about a second later. Anyone else — the
// access code without the owner login, or an ally's view-only code — sees the same rows, disabled.
(function () {
  "use strict";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const two = (n) => String(n).padStart(2, "0");
  const when = (t) => { const d = new Date(t * 1000); return `${d.getMonth() + 1}/${d.getDate()} ${two(d.getHours())}:${two(d.getMinutes())}`; };
  const GROUPS = ["메타 하네스", "키트", "실험", "고정화", "모델", "감시", "터널"];
  const UI = {
    "kit.read_full": ["메타 하네스", "M0 자기 도구 끝까지 읽기", "read_tool이 도구 파일을 3만 자까지 통째로 보여 줘요"],
    "kit.bdi": ["메타 하네스", "M1 BDI 칸", "손님 말이 오면 행동에 belief·desire·intention 칸을 둬요"],
    "kit.shortlist": ["메타 하네스", "M2 후보 도구 수", "대기 메시지마다 붙이는 관련 도구 수예요. 0이면 꺼져요"],
    "kit.mind_review": ["메타 하네스", "M3 핸들러 초안 검토", "결제서 없는 핸들러 답을 초안으로 에이전트에게 넘겨요"],
    "kit.forge_review": ["메타 하네스", "M4 forge 점검", "도구 코드의 과한 정규식·단어 목록을 찾아 고치라고 말해요"],
    "kit.restock_window": ["키트", "도매 창 사실 한 줄", "429가 알려 준 도매 창을 매 단계 사실로 실어요"],
    "kit.hold_seconds": ["키트", "결제서 홀딩(초)", "서명한 결제서가 유닛을 잡아 두는 시간이에요"],
    "kit.calls_per_hour": ["키트", "모델 호출 시간당 상한", "에이전트가 한 시간에 부를 수 있는 모델 호출 수예요. 0이면 상한 없음"],
    "kit.tool_sandbox": ["키트", "도구 샌드박스", "에이전트 도구가 .kit/와 키 파일을 읽거나 쓰지 못하게 OS가 막아요"],
    "exp.enabled": ["실험", "에이전트 실험 나누기", "에이전트가 experiments.json에 선언한 실험대로 손님을 나눠요. 켜면 에이전트가 이 기능을 알게 돼요"],
    "consolidate.on": ["고정화", "교훈 고정화", "몇 시간마다 lessons.md, 21시 하루 정리를 써요"],
    "consolidate.hours": ["고정화", "고정화 간격(시간)", "교훈을 다시 쓰는 간격이에요"],
    "consolidate.cli": ["고정화", "교훈 쓰는 CLI", "lessons.md를 다시 쓰는 도구예요"],
    [["consolidate", "model"].join(".")]: ["고정화", "그 CLI의 모델", "비우면 CLI 기본 모델이에요"],
    "consolidate.compare": ["고정화", "다른 CLI와 비교", "같은 입력을 다른 CLI로도 돌려 .kit/consolidate-compare에 남겨요"],
    "relay.order": ["모델", "중계 순서", "모델 중계가 시도하는 순서예요(쉼표로 구분)"],
    "relay.claude_model": ["모델", "중계의 claude 모델", "agent.json이 모델을 정하지 않을 때 claude CLI가 쓰는 모델이에요"],
    "relay.deadline": ["모델", "중계 마감(초)", "요청 하나에 모든 경로를 합쳐 쓰는 시간이에요"],
    "model.second_path": ["모델", "두 번째 모델 경로", "첫 경로가 끊기면 다른 경로로 보내요"],
    "model.second_max_per_hour": ["모델", "두 번째 경로 시간당 상한", "한 시간에 두 번째 경로로 보낼 수 있는 호출 수예요"],
    "model.second_hold": ["모델", "두 번째 경로 유지(초)", "두 번째 경로가 답한 뒤 그 경로를 계속 쓰는 시간이에요"],
    "hermes.nudge": ["감시", "Hermes 넛지", "Hermes가 에이전트에게 직접 말을 걸 수 있어요(3세대는 보류)"],
    "tunnel.a2a": ["터널", "A2A 터널", "run_r4.sh를 다시 켤 때만 읽어요"],
    "tunnel.app": ["터널", "앱 터널", "run_r4.sh를 다시 켤 때만 읽어요"],
  };
  const label = (n) => (UI[n] || [null, n])[1];

  const sess = { owner: false, csrf: null, dev_ok: true, locked_until: null };
  async function session() {
    try {
      const r = await fetch("/api/dev/session", { cache: "no-store" });
      if (r.ok) Object.assign(sess, await r.json());
    } catch (e) { /* the app is restarting */ }
    return sess;
  }
  async function post(url, body) {
    const r = await fetch(url, { method: "POST", headers: { "content-type": "application/json", "x-owner-csrf": sess.csrf || "" }, body: JSON.stringify(body) });
    let j = {};
    try { j = await r.json(); } catch (e) { j = { error: "HTTP " + r.status }; }
    if (r.status === 403 && j.login) { sess.owner = false; sess.csrf = null; }
    return { ok: r.ok, j };
  }
  async function login(key) {
    const res = await post("/api/dev/login", { key });
    if (res.ok) Object.assign(sess, res.j, { owner: true });
    return res;
  }
  async function logout() { await post("/api/dev/logout", {}); sess.owner = false; sess.csrf = null; }

  function control(f, id, off) {
    const dis = off ? "disabled" : "";
    const lab = `aria-labelledby="${id}-l"`;
    if (f.kind === "bool") {
      return `<button type="button" class="flag-sw" role="switch" id="${id}" aria-checked="${f.value ? "true" : "false"}" data-flag="${esc(f.name)}" ${dis} ${lab}><span class="knob" aria-hidden="true"></span><span class="sw-t">${f.value ? "켜짐" : "꺼짐"}</span></button>`;
    }
    if (f.choices) {
      return `<select id="${id}" data-flag="${esc(f.name)}" ${dis} ${lab}>${f.choices.map((c) => `<option ${c === f.value ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>`;
    }
    if (f.kind === "int" || f.kind === "float") {
      return `<input id="${id}" class="num" type="number" inputmode="decimal" step="${f.kind === "int" ? 1 : 0.25}" value="${esc(f.value)}" data-flag="${esc(f.name)}" ${dis} ${lab}>`;
    }
    return `<input id="${id}" type="text" value="${esc(f.value)}" placeholder="(비어 있음)" data-flag="${esc(f.name)}" ${dis} ${lab}>`;
  }

  // mount(box, {why: bool, onSummary(text)}): draws the switches into box and keeps them in step
  function mount(box, opts = {}) {
    let data = null;
    const msg = (t) => { const m = box.querySelector(".flags-msg"); if (m) m.textContent = t; };
    function draw() {
      if (!data) return;
      const can = data.can_edit;
      const groups = Object.fromEntries(GROUPS.map((g) => [g, []]));
      for (const f of data.flags) {
        const ui = UI[f.name] || ["기타", f.name, f.doc];
        (groups[ui[0]] = groups[ui[0]] || []).push([f, ui]);
      }
      const lock = can ? "" : `<p class="howto flags-lock">${data.dev_ok === false ? "퀵 터널로 열린 앱이라 스위치를 바꿀 수 없어요." : "지금 값만 보여요. 바꾸려면 운영 탭에서 주인 로그인을 해 주세요."}</p>`;
      const why = can && opts.why ? `<label class="flag-why">바꾸는 이유(기록에 남아요, 비워도 돼요) <input type="text" id="flag-why" maxlength="300" placeholder="예: M4 오경보 확인"></label>` : "";
      const keepWhy = box.querySelector("#flag-why")?.value || "";
      box.innerHTML = lock + why + Object.entries(groups).filter(([, rows]) => rows.length).map(([g, rows]) => `<h4 class="flag-g">${esc(g)}</h4><ul class="flag-list">${rows.map(([f, ui]) => {
        const off = !can || !f.hot || f.pinned;
        const note = !f.hot ? "여기서는 바꿀 수 없어요" : f.pinned ? "환경변수로 고정돼 있어요" : "";
        const id = "fl-" + f.name.replace(/\W/g, "-");
        return `<li class="flag${off ? " is-off" : ""}">
          <div class="flag-t"><span class="nm" id="${id}-l">${esc(ui[1])}</span>${f.agent ? ' <span class="tag-agent">에이전트에게 닿음</span>' : ""}
          <span class="cq">${esc(ui[2])}.${note ? " " + esc(note) + "." : ""}${f.changed_at ? ` 마지막 변경 <span class="num">${when(f.changed_at)}</span>` : ""}</span></div>
          <div class="flag-c">${control(f, id, off)}</div></li>`;
      }).join("")}</ul>`).join("") + `<p class="flags-msg" role="status" aria-live="polite"></p>`;
      if (keepWhy && box.querySelector("#flag-why")) box.querySelector("#flag-why").value = keepWhy;
      const bools = data.flags.filter((f) => f.kind === "bool");
      opts.onSummary?.(`${bools.filter((f) => f.value).length}/${bools.length} 켜짐${can ? "" : " · 보기 전용"}`);
    }
    async function load() {
      if (box.contains(document.activeElement) && document.activeElement.tagName !== "BUTTON") return;   // never redraw under typing
      try {
        const r = await fetch("/api/flags", { cache: "no-store" });
        if (r.ok) { data = await r.json(); draw(); opts.onLoad?.(true); } else opts.onLoad?.(false);
      } catch (e) { opts.onLoad?.(false); }
    }
    async function set(name, value, el) {
      el.disabled = true;
      msg(`${label(name)} 바꾸는 중…`);
      const why = box.querySelector("#flag-why")?.value || "";
      const { ok, j } = await post("/api/flags", { flag: name, value, why });
      const v = j.value === true ? "켜짐" : j.value === false ? "꺼짐" : j.value === "" ? "(비어 있음)" : j.value;
      await new Promise((res) => setTimeout(res, 1200));
      await load();
      msg(ok ? `${label(name)}: ${v}(으)로 바꿨어요. 1초 안에 반영돼요.` : `바꾸지 못했어요: ${j.error}`);
    }
    box.addEventListener("click", (e) => {
      const b = e.target.closest(".flag-sw");
      if (b && !b.disabled) set(b.dataset.flag, b.getAttribute("aria-checked") !== "true", b);
    });
    box.addEventListener("change", (e) => {
      const el = e.target;
      if (el.dataset.flag && !el.disabled && el.tagName !== "BUTTON") set(el.dataset.flag, el.value, el);
    });
    load();
    return { load };
  }

  window.FlagsUI = { session, post, login, logout, mount, label, sess, esc, when };
})();

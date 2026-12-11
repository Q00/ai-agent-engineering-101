// 12/09 (owner): the switches, shared by 설계 › 스위치 (a read-only summary) and 운영 (the controls). /api/flags lists
// every flag; an owner session (운영 탭's 주인 확인, .kit/owner.key) may change one, and the kit uses the new value
// about a second later. Anyone else — the access code without the owner login, or an ally's view-only code — sees the
// same values with the controls disabled.
// 12/09 design review (trio + KWCAG): focus stays on the control that was changed; the result shows in that row and
// in one live region that is never redrawn; selects and number/text fields save only on 적용 or Enter; groups fold.
(function () {
  "use strict";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // Latin words (M0, BDI, CLI) in Pretendard: the hand font draws them uneven
  const lat = (s) => String(s ?? "").split(/([A-Za-z][A-Za-z0-9_.]*)/).map((p, i) => (i % 2 ? `<span class="lat">${esc(p)}</span>` : esc(p))).join("");
  const two = (n) => String(n).padStart(2, "0");
  const when = (t) => { const d = new Date(t * 1000); return `${d.getMonth() + 1}/${d.getDate()} ${two(d.getHours())}:${two(d.getMinutes())}`; };
  const GROUPS = ["메타 하네스", "키트", "실험", "고정화", "모델", "감시", "터널"];
  const UI = {
    "kit.read_full": ["메타 하네스", "M0 자기 도구 끝까지 읽기", "read_tool이 도구 파일을 3만 자까지 통째로 보여 줘요"],
    "kit.bdi": ["메타 하네스", "M1 BDI 칸", "손님 말이 오면 행동 전에 믿음, 바람, 의도를 한 칸씩 적어요"],
    "kit.shortlist": ["메타 하네스", "M2 후보 도구 수", "대기 메시지마다 붙이는 관련 도구 수예요. 0이면 꺼져요"],
    "kit.mind_review": ["메타 하네스", "M3 핸들러 초안 검토", "결제서 없는 핸들러 답을 초안으로 에이전트에게 넘겨요"],
    "kit.forge_review": ["메타 하네스", "M4 forge 점검", "도구를 만들(forge) 때 과한 정규식이나 단어 목록을 찾아 고치라고 말해요. 막지는 않아요"],
    // 12/10 design fix F10: names that do not look alike; F3: the values read in Korean (VAL below)
    "front.decide": ["메타 하네스", "M5 손님 첫수 고르기", "꺼짐이면 묻지 않아요. 기록만이면 Decision 모델이 고른 것을 적기만 해요. 손님 절반이면 대화 절반에서, 켜짐이면 모든 대화에서, 고른 읽기 전용 도구를 키트가 먼저 돌려 봐요. 답과 결제서는 여전히 에이전트가 써요"],
    "front.decide_model": ["메타 하네스", "M5 판단에 쓰는 모델", "오픈라우터 판단 API(Decisions API)의 모델 이름이에요"],
    "front.decide_min_p": ["메타 하네스", "M5 먼저 돌릴 확률 문턱(0.34~0.99)", "고른 도구의 확률이 이 값 이상일 때만 키트가 먼저 돌려요"],
    "front.decide_timeout": ["메타 하네스", "M5 판단 기다리는 시간(초)", "넘기면 지금처럼 에이전트에게 바로 넘겨요"],
    "front.decide_rank": ["메타 하네스", "M5 후보 도구 순서에 쓰기", "켜면 M2 후보 도구를 Decision 모델 확률 순으로 정렬해요"],
    "front.decide_day_cap": ["메타 하네스", "M5 하루 판단 상한", "예산 안전판이에요. 도달하면 다음 날이나 키트를 다시 켤 때까지 묻지 않고 지금처럼 에이전트에게 넘겨요. 셈은 키트 메모리에 있어 다시 켜면 0부터 세고, 기록만일 때의 판단도 세요"],
    "kit.restock_window": ["키트", "도매 창 사실 한 줄", "429가 알려 준 도매 창을 매 단계 사실로 실어요"],
    "kit.hold_seconds": ["키트", "결제서 홀딩(초)", "서명한 결제서가 유닛을 잡아 두는 시간이에요"],
    "kit.calls_per_hour": ["키트", "모델 호출 시간당 상한", "에이전트가 한 시간에 부를 수 있는 모델 호출 수예요. 0이면 상한 없음"],
    "kit.tool_sandbox": ["키트", "도구 샌드박스", "에이전트 도구가 .kit/와 키 파일을 읽거나 쓰지 못하게 OS가 막아요"],
    "exp.enabled": ["실험", "에이전트 실험 나누기", "에이전트가 experiments.json에 적은 실험대로 손님을 나눠요. 켜면 에이전트가 이 기능을 알게 돼요"],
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
    "model.customer_fast": ["모델", "손님 턴 빠른 길", "손님이 답을 기다리는 동안의 호출은 두 번째 길(모델 중계)로 먼저 보내요. 실패하면 평소 길(시장 데스크)로 가요"],
    "model.customer_fast_per_hour": ["모델", "빠른 길 시간당 상한", "두 번째 길이 평소 길 고장을 대신하는 몫과 따로 세요"],
    "hermes.nudge": ["감시", "Hermes 넛지", "Hermes가 에이전트에게 직접 말을 걸 수 있어요(3세대는 보류)"],
    "tunnel.a2a": ["터널", "A2A 터널", "run_r4.sh를 다시 켤 때만 읽어요"],
    "tunnel.app": ["터널", "앱 터널", "run_r4.sh를 다시 켤 때만 읽어요"],
  };
  const label = (n) => (UI[n] || [null, n])[1];
  // 으로/로 after a value: no final consonant or ㄹ -> 로 (켜짐으로, 꺼짐으로, 5로, sonnet으로 reads as written)
  const ro = (w) => {
    const c = String(w).trim().slice(-1), code = c.charCodeAt(0);
    if (code >= 0xac00 && code <= 0xd7a3) { const j = (code - 0xac00) % 28; return j === 0 || j === 8 ? "로" : "으로"; }
    if (/[0-9]/.test(c)) return "136780".includes(c) ? "으로" : "로";
    return "(으)로";
  };
  // 12/10 design fix F3/F11: a choice's value stays English on the wire; the screen reads it in Korean
  const VAL = { "front.decide": { off: "꺼짐", shadow: "기록만", ab: "손님 절반", on: "켜짐" } };
  const tv = (name, v) => (VAL[name] && VAL[name][v]) || String(v);
  const show = (f) => (f.kind === "bool" ? (f.value ? "켜짐" : "꺼짐") : f.value === "" ? "(비어 있음)" : tv(f.name, f.value));

  const sess = { owner: false, csrf: null, dev_ok: true, locked_until: null };
  async function session() {
    try {
      const r = await fetch("/api/dev/session", { cache: "no-store" });
      if (r.ok) Object.assign(sess, await r.json());
    } catch (e) { /* the app is restarting */ }
    return sess;
  }
  // one answer shape for every call: {ok, j}; a non-JSON answer (a 500 page, a restart) becomes a sentence, never a parser error
  async function call(url, body) {
    try {
      const r = await fetch(url, body === undefined ? { cache: "no-store" } : {
        method: "POST", headers: { "content-type": "application/json", "x-owner-csrf": sess.csrf || "" }, body: JSON.stringify(body) });
      let j = null;
      try { j = await r.json(); } catch (e) { j = null; }
      if (!j) j = { error: r.status >= 500 ? `키트가 답하지 못했어요(HTTP ${r.status}). 잠시 뒤 다시 해 주세요` : `HTTP ${r.status}` };
      if (r.status === 403 && j.login) { sess.owner = false; sess.csrf = null; }
      return { ok: r.ok, j };
    } catch (e) {
      return { ok: false, j: { error: "키트에 닿지 않아요. 재시작 중이면 30초쯤 뒤 다시 해 주세요" } };
    }
  }
  const post = (url, body) => call(url, body);
  async function login(key) {
    const res = await post("/api/dev/login", { key });
    if (res.ok) Object.assign(sess, res.j, { owner: true });
    return res;
  }
  async function logout() { await post("/api/dev/logout", {}); sess.owner = false; sess.csrf = null; }

  function control(f, id, off) {
    const dis = off ? "disabled" : "";
    const aria = `aria-labelledby="${id}-l" aria-describedby="${id}-d ${id}-s"`;
    if (f.kind === "bool") {
      return `<button type="button" class="flag-sw" role="switch" id="${id}" aria-checked="${f.value ? "true" : "false"}" data-flag="${esc(f.name)}" ${dis} ${aria}><span class="knob" aria-hidden="true"></span><span class="sw-t">${f.value ? "켜짐" : "꺼짐"}</span></button>`;
    }
    const field = f.choices
      ? `<select id="${id}" data-flag="${esc(f.name)}" ${dis} ${aria}>${f.choices.map((c) => `<option value="${esc(c)}" ${c === f.value ? "selected" : ""}>${esc(tv(f.name, c))}</option>`).join("")}</select>`
      : f.kind === "int" || f.kind === "float"
        ? `<input id="${id}" class="num" type="number" inputmode="decimal" step="${f.kind === "int" ? 1 : 0.25}" value="${esc(f.value)}" data-flag="${esc(f.name)}" ${dis} ${aria}>`
        : `<input id="${id}" type="text" value="${esc(f.value)}" placeholder="(비어 있음)" data-flag="${esc(f.name)}" ${dis} ${aria}>`;
    return `<span class="flag-field">${field}<button type="button" class="flag-apply" id="${id}-apply" data-for="${id}" aria-label="${esc(label(f.name))} 적용" ${dis}>적용</button></span>`;
  }

  // mount(box, opts): opts.readonly (설계: values only), opts.level (heading level of the group titles), opts.why (a
  // reason field), opts.changes() -> {flag: {ts, by}} (changes since start, from the history), opts.lock (sentence
  // when the controls are locked), opts.onSummary(text), opts.onLoad(ok)
  function mount(box, opts = {}) {
    let data = null, drawn = "";
    const level = opts.level || 3;
    const open = new Set(opts.openGroups || []);
    const rowMsg = {};                     // flag -> sentence shown in its row until the next change
    let live = box.parentNode.querySelector(":scope > .flags-live");
    if (!live) {                           // one live region, next to the box and never redrawn (KWCAG 7.3.1)
      live = document.createElement("p");
      live.className = "sr-only flags-live"; live.setAttribute("role", "status"); live.setAttribute("aria-live", "polite");
      box.after(live);
    }
    const busy = new Set();

    function draw() {
      if (!data) return;
      const can = data.can_edit && !opts.readonly;
      const focusId = box.contains(document.activeElement) ? document.activeElement.id : null;
      const keepWhy = box.querySelector("#flag-why")?.value || "";
      const groups = Object.fromEntries(GROUPS.map((g) => [g, []]));
      for (const f of data.flags) {
        const ui = UI[f.name] || ["기타", f.name, f.doc];
        (groups[ui[0]] = groups[ui[0]] || []).push([f, ui]);
      }
      const changes = opts.changes ? opts.changes() : {};
      let html = "";
      if (opts.readonly) {
        html = `<p class="howto flags-to"><a href="/dev.html#sw">운영 탭에서 바꿔요</a></p>` +
          Object.entries(groups).filter(([, r]) => r.length).map(([g, rows]) => `<h${level} class="flag-g">${esc(g)}</h${level}><ul class="flag-ro">${rows.map(([f, ui]) =>
            `<li><span class="nm">${lat(ui[1])}</span><span class="v${f.kind === "bool" ? (f.value ? " on" : " off") : " num"}">${esc(show(f))}</span></li>`).join("")}</ul>`).join("");
      } else {
        const lock = can ? "" : `<p class="howto flags-lock">${data.dev_ok === false ? "퀵 터널로 열린 앱이라 스위치를 바꿀 수 없어요." : esc(opts.lock || "지금 값만 보여요. 바꾸려면 운영 탭에서 주인 로그인을 해 주세요.")}</p>`;
        const why = can && opts.why ? `<label class="flag-why"><span>바꾸는 이유 <small>기록에 남아요. 비워도 돼요</small></span><input type="text" id="flag-why" maxlength="300" placeholder="예: M4 오경보 확인"></label>` : "";
        html = lock + why + Object.entries(groups).filter(([, r]) => r.length).map(([g, rows]) => {
          const bools = rows.filter(([f]) => f.kind === "bool");
          const sum = bools.length ? `${bools.filter(([f]) => f.value).length}/${bools.length} 켜짐` : `${rows.length}개`;
          const gid = "flg-" + GROUPS.indexOf(g) + "-" + (box.id || "b");
          const isOpen = open.has(g);
          return `<div class="flag-grp" data-g="${esc(g)}"><h${level} class="flag-gh"><button type="button" class="flag-gbtn" id="${gid}-b" aria-expanded="${isOpen}" aria-controls="${gid}"><span class="flag-g">${esc(g)}</span><span class="g-sum">${sum}</span></button></h${level}><ul class="flag-list" id="${gid}"${isOpen ? "" : " hidden"}>${rows.map(([f, ui]) => {
            const off = !can || !f.hot || f.pinned;
            const note = !f.hot ? "여기서는 바꿀 수 없어요." : f.pinned ? "환경변수로 고정돼 있어요." : "";
            const id = "fl-" + f.name.replace(/\W/g, "-");
            const ch = changes[f.name];
            const st = rowMsg[f.name] || (ch ? `${ch.by} ${when(ch.ts)}에 바꿈` : "");
            return `<li class="flag${busy.has(f.name) ? " is-busy" : ""}" aria-busy="${busy.has(f.name)}">
              <div class="flag-t"><span class="nm" id="${id}-l">${lat(ui[1])}</span>${f.agent ? '<span class="tag-agent">에이전트에게 닿음</span>' : ""}
              <span class="cq" id="${id}-d">${esc(ui[2])}.${note ? " " + note : ""}</span>
              <span class="flag-st" id="${id}-s">${esc(st)}</span></div>
              <div class="flag-c">${control(f, id, off)}</div></li>`;
          }).join("")}</ul></div>`;
        }).join("");
      }
      box.innerHTML = html;
      if (keepWhy && box.querySelector("#flag-why")) box.querySelector("#flag-why").value = keepWhy;
      if (focusId) document.getElementById(focusId)?.focus();
      const bools = data.flags.filter((f) => f.kind === "bool");
      opts.onSummary?.(`${bools.filter((f) => f.value).length}/${bools.length} 켜짐${can || opts.readonly ? "" : " · 보기 전용"}`);
    }
    async function load(force) {
      const a = document.activeElement;
      if (!force && box.contains(a) && (a.tagName === "INPUT" || a.tagName === "SELECT")) return;   // never redraw under typing
      const { ok, j } = await call("/api/flags");
      if (ok) { data = j; refresh(force); }
      opts.onLoad?.(ok);
    }
    // draws only when what the rows show has changed (a screen reader reading the list is left alone)
    function refresh(force) {
      if (!data) return;
      const key = JSON.stringify(data) + JSON.stringify(opts.changes ? opts.changes() : {}) + JSON.stringify(rowMsg) + [...busy];
      if (force || key !== drawn) { drawn = key; draw(); }
    }
    async function set(name, value, row) {
      if (busy.has(name)) return;
      busy.add(name);
      rowMsg[name] = "바꾸는 중…";
      row?.classList.add("is-busy"); row?.setAttribute("aria-busy", "true");
      const st = row?.querySelector(".flag-st"); if (st) st.textContent = "바꾸는 중…";
      const why = box.querySelector("#flag-why")?.value || "";
      const { ok, j } = await post("/api/flags", { flag: name, value, why });
      await new Promise((res) => setTimeout(res, 1200));
      busy.delete(name);
      const v = j.value === true ? "켜짐" : j.value === false ? "꺼짐" : j.value === "" ? "빈 값" : tv(name, j.value);
      const reason = String(j.error || "").replace(/^\S+: .* is out of range$/, "범위 밖의 값이에요").replace(/^\S+ is (true or false|an integer|a number|str)\b.*$/, "형식이 맞지 않아요");
      rowMsg[name] = ok ? `${v}${ro(v)} 바꿨어요. 1초 안에 반영돼요` : `바꾸지 못했어요: ${reason}`;
      await load(true);                    // the row is redrawn even with focus in its field (focus comes back by id)
      const id = "fl-" + name.replace(/\W/g, "-");
      const ctl = document.getElementById(id);
      if (ctl && ctl.tagName !== "BUTTON") (ok ? ctl.removeAttribute("aria-invalid") : ctl.setAttribute("aria-invalid", "true"));
      live.textContent = `${label(name)}: ${rowMsg[name]}`;
    }
    box.addEventListener("click", (e) => {
      const b = e.target.closest(".flag-sw");
      if (b && !b.disabled) { set(b.dataset.flag, b.getAttribute("aria-checked") !== "true", b.closest(".flag")); return; }
      const ap = e.target.closest(".flag-apply");
      if (ap && !ap.disabled) {
        const el = document.getElementById(ap.dataset.for);
        set(el.dataset.flag, el.value, ap.closest(".flag"));
      }
    });
    box.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.target.matches("input[data-flag]") && !e.isComposing) {
        e.preventDefault();
        set(e.target.dataset.flag, e.target.value, e.target.closest(".flag"));
      }
    });
    box.addEventListener("click", (e) => {
      const gb = e.target.closest(".flag-gbtn");
      if (!gb) return;
      const g = gb.closest(".flag-grp").dataset.g, list = document.getElementById(gb.getAttribute("aria-controls"));
      const now = gb.getAttribute("aria-expanded") !== "true";
      gb.setAttribute("aria-expanded", String(now)); list.hidden = !now;
      now ? open.add(g) : open.delete(g);
    });
    load();
    return { load, redraw: () => refresh(false) };
  }

  window.FlagsUI = { session, post, call, login, logout, mount, label, sess, esc, lat, when, UI, tv };
})();

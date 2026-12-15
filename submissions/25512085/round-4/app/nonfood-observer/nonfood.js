(() => {
  "use strict";

  const root = document.getElementById("nonfood-observer");
  if (!root) return;

  const refreshMs = 30_000;
  const maxAgeMs = 300_000;
  const ints = new Intl.NumberFormat("ko-KR");
  const clock = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23"
  });
  const part = (name) => root.querySelector(`[data-nf="${name}"]`);
  const status = part("status");
  const board = part("data");
  const householdFilter = part("household");
  const productFilter = part("product");
  const since = part("since");
  const forum = part("forum");
  const shop = part("shop");
  let snapshot = null;
  let expiry;
  let latestRequest = 0;

  const object = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
  const text = (value) => typeof value === "string" && value.trim().length > 0;
  const stamp = (value) => Number.isSafeInteger(value) && Math.abs(value) <= 8.64e12;
  const optionalStamp = (value) => value === null || stamp(value);
  const at = (value) => `${clock.format(value * 1000)} KST`;
  const lower = (value) => value.toLocaleLowerCase("ko-KR");

  function validReturn(value) {
    return object(value) && ["present", "unknown", "estimated"].includes(value.state) &&
      optionalStamp(value.earliest) && optionalStamp(value.latest);
  }

  function validRows(items) {
    return Array.isArray(items) && items.every((row) => object(row) &&
      text(row.household) && text(row.sku) && text(row.name) &&
      Number.isSafeInteger(row.count) && row.count >= 0 && stamp(row.last_at) &&
      validReturn(row.return));
  }

  function valid(data) {
    return object(data) && data.schema === 1 && stamp(data.generated_at) && data.window_days === 7 &&
      object(data.forum) && ["ready", "unavailable"].includes(data.forum.state) && validRows(data.forum.items) &&
      object(data.shop) && ["ready", "not_recorded", "unavailable"].includes(data.shop.state) &&
      optionalStamp(data.shop.since) && validRows(data.shop.items);
  }

  function freshness(data) {
    const age = Date.now() - data.generated_at * 1000;
    if (age > maxAgeMs) return "관측기 출력이 5분을 넘어 집계를 숨겼습니다.";
    if (age < -10_000) return "관측기 출력 시각이 현재보다 10초 넘게 앞서 집계를 숨겼습니다.";
    return null;
  }

  function element(tag, label, className) {
    const node = document.createElement(tag);
    if (label !== undefined) node.textContent = label;
    if (className) node.className = className;
    return node;
  }

  function marketReturn({ state, earliest, latest }) {
    if (state === "present") return "이미 시장에 진열됨";
    if (state === "estimated" && earliest !== null && latest !== null && earliest < latest) {
      return `조건부 추정: ${at(earliest)} ~ ${at(latest)}`;
    }
    return "시장 복귀 시점 미확인";
  }

  function renderSource(target, source, countLabel, empty) {
    if (source.state !== "ready") {
      const message = source.state === "not_recorded"
        ? "매장 A2A 기록이 수집되지 않았습니다. 문의 0건을 뜻하지 않습니다."
        : "현재 이 출처의 집계를 확인할 수 없습니다.";
      target.replaceChildren(element("p", message, "mc-note"));
      return;
    }
    const household = lower(householdFilter.value.trim());
    const product = lower(productFilter.value.trim());
    const rows = source.items.filter((row) => lower(row.household).includes(household) &&
      (lower(row.name).includes(product) || lower(row.sku).includes(product)));
    if (!rows.length) {
      const message = source.items.length ? "검색 조건에 맞는 문의가 없습니다." : empty;
      target.replaceChildren(element("p", message, "mc-note"));
      return;
    }

    const table = element("table", undefined, "mc-table");
    const head = table.createTHead().insertRow();
    for (const label of ["가구", "상품", countLabel, "마지막 문의", "시장 복귀"]) {
      const th = element("th", label);
      th.scope = "col";
      head.append(th);
    }
    const body = table.createTBody();
    for (const row of rows) {
      const line = body.insertRow();
      line.insertCell().textContent = row.household;
      line.insertCell().append(element("span", row.name), element("small", row.sku));
      line.insertCell().textContent = `${ints.format(row.count)}건`;
      line.insertCell().textContent = at(row.last_at);
      line.insertCell().textContent = marketReturn(row.return);
    }
    target.replaceChildren(table);
  }

  function render(data) {
    renderSource(forum, data.forum, "게시글 수", "최근 7일간 표시할 공개 포럼 문의가 없습니다.");
    renderSource(shop, data.shop, "메시지 수", "집계 범위에서 표시할 매장 A2A 문의가 없습니다.");
    since.hidden = data.shop.state !== "ready";
    since.textContent = since.hidden ? "" : data.shop.since === null
      ? "기록 시작 시각 미확인"
      : `기록 시작: ${at(data.shop.since)}`;
  }

  function hide(message) {
    clearTimeout(expiry);
    snapshot = null;
    board.hidden = true;
    forum.replaceChildren();
    shop.replaceChildren();
    since.textContent = "";
    if (status.textContent !== message) status.textContent = message;
  }

  function checkExpiry() {
    clearTimeout(expiry);
    if (!snapshot) return;
    const reason = freshness(snapshot);
    if (reason) hide(reason);
    else expiry = setTimeout(checkExpiry, snapshot.generated_at * 1000 + maxAgeMs - Date.now() + 1);
  }

  async function refresh() {
    const request = ++latestRequest;
    checkExpiry();
    try {
      const response = await fetch("/nonfood-observer/summary.json", {
        credentials: "same-origin", mode: "same-origin", cache: "no-store"
      });
      if (!response.ok) throw new Error("Fetch failed");
      const data = await response.json();
      if (request !== latestRequest) return;
      if (!valid(data)) {
        hide("관측 요약 형식을 확인하지 못했습니다.");
        return;
      }
      const reason = freshness(data);
      if (reason) {
        hide(reason);
        return;
      }
      snapshot = data;
      render(data);
      status.textContent = `관측기 출력 ${at(data.generated_at)}`;
      board.hidden = false;
      checkExpiry();
    } catch {
      if (request === latestRequest) hide("관측 요약을 불러오지 못했습니다.");
    }
  }

  for (const filter of [householdFilter, productFilter]) {
    filter.addEventListener("input", () => {
      checkExpiry();
      if (snapshot) render(snapshot);
    });
  }
  document.addEventListener("visibilitychange", checkExpiry);
  refresh();
  setInterval(refresh, refreshMs);
})();

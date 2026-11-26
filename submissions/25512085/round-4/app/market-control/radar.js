(() => {
  "use strict";

  const dashboard = document.getElementById("market-control");
  const summary = document.getElementById("market-observer-summary");
  if (!dashboard && !summary) return;

  const refreshMs = 30_000;
  const maxAgeMs = 300_000;
  const unknown = "미확인";
  const ints = new Intl.NumberFormat("ko-KR");
  const clock = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23"
  });
  const statuses = {
    selected: "다음 단계 제안", abstained: "판단 보류", step_limit: "검토 단계 한도 도달",
    model_unavailable: "판단 모델 사용 불가", model_disabled: "판단 모델 비활성"
  };
  const steps = {
    observe: "추가 관찰", hold_one: "1개 확보 검토", buy_one: "1개 매입 검토",
    request_wholesale_quote: "도매 견적 요청 검토", review_forum_draft: "게시글 초안 검토",
    recheck_buyer_demand: "구매 수요 재확인", compare_competitor_prices: "경쟁 가격 비교",
    verify_unit_cost: "단위 원가 확인", verify_remaining_life: "잔여 판매 가능 기간 확인",
    reconcile_cash: "현금 잔액 대조"
  };

  const object = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
  const count = (value) => Number.isSafeInteger(value) && value >= 0;
  const stamp = (value) => Number.isSafeInteger(value) && Math.abs(value) <= 8.64e12;
  const string = (value) => typeof value === "string" && value.length > 0;
  const bool = (value) => typeof value === "boolean";
  const nullable = (check, value) => value === null || check(value);
  const stage = (value) => value === "matched" || value === "unconfirmed";
  const product = (value) => object(value) && string(value.sku) && string(value.name);
  function valid(data) {
    if (!object(data) || data.schema !== 1 || !stamp(data.generated_at) ||
        !count(data.through_seq) || data.inquiries !== null) return false;
    const { village, coverage, market_sales, demand, pipeline } = data;
    return object(village) && nullable(stamp, village.observed_at) &&
      ["part", "weather"].every((key) => nullable(string, village[key])) &&
      ["market_day", "payday", "restock_open"].every((key) => nullable(bool, village[key])) &&
      object(coverage) && ["registered", "in_town", "matched"].every((key) => nullable(count, coverage[key])) &&
      Array.isArray(market_sales) && market_sales.every((row) => product(row) && count(row.settled) && count(row.households)) &&
      Array.isArray(demand) && demand.every((row) => product(row) && count(row.households) && nullable(count, row.public_stock)) &&
      object(pipeline) && stage(pipeline.inventory) && stage(pipeline.operations) &&
      pipeline.execution === "unconfirmed" && nullable((value) =>
        object(value) && string(value.status) && ["sku", "name", "next_step"].every((key) =>
          nullable(string, value[key])), pipeline.decision);
  }

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }
  const at = (value) => value === null ? unknown : `${clock.format(value * 1000)} KST`;
  const num = (value, unit) => value === null ? unknown : `${ints.format(value)}${unit}`;
  const yesNo = (value, yes = "예", no = "아니요") => value === null ? unknown : value ? yes : no;
  const matched = (value) => value === "matched" ? "관측 기준 일치" : unknown;
  const translate = (labels, value) => Object.hasOwn(labels, value) ? labels[value] : unknown;
  const by = (key) => (a, b) => b[key] - a[key] || a.sku.localeCompare(b.sku);
  const freshness = (data) => {
    const age = Date.now() - data.generated_at * 1000;
    if (age < -10_000) return "관측기 출력 시각이 현재보다 10초 넘게 앞서 집계를 숨겼습니다.";
    if (age > maxAgeMs) return "관측기 출력이 5분을 넘어 집계를 숨겼습니다.";
    return null;
  };

  let compact;
  if (summary) {
    const head = element("div", undefined, "mc-summary-head");
    const title = element("h2", "시장 레이더");
    title.id = "mc-summary-heading";
    const link = element("a", "시장 레이더 상세 보기 →");
    link.href = "/market-control/index.html";
    head.append(title, link);
    summary.setAttribute("aria-labelledby", title.id);
    const status = element("p", "관측 요약을 불러오는 중입니다.", "mc-status");
    status.setAttribute("role", "status");
    const data = element("div", undefined, "mc-summary-grid");
    data.hidden = true;
    summary.replaceChildren(head, status, data);
    compact = { status, data };
  }

  const part = (name) => dashboard?.querySelector(`[data-mc="${name}"]`);
  const filter = part("filter");
  let snapshot = null;
  let latestRequest = 0;
  let expiry;

  function facts(target, entries) {
    target.replaceChildren(...entries.flatMap(([label, text]) => [
      element("dt", label), element("dd", text)
    ]));
  }

  function table(target, rows, columns, empty) {
    const query = filter.value.trim().toLocaleLowerCase("ko-KR");
    const matching = rows.filter(({ name, sku }) =>
      name.toLocaleLowerCase("ko-KR").includes(query) || sku.toLowerCase().includes(query));
    if (!matching.length) {
      target.replaceChildren(element("p", rows.length ? "검색 조건에 맞는 상품이 없습니다." : empty, "mc-note"));
      return;
    }
    const result = element("table", undefined, "mc-table");
    const head = result.createTHead().insertRow();
    for (const label of ["상품", ...columns.map(([label]) => label)]) {
      const th = element("th", label);
      th.scope = "col";
      head.append(th);
    }
    const body = result.createTBody();
    for (const row of matching) {
      const line = body.insertRow();
      line.insertCell().append(element("span", row.name), element("small", row.sku));
      for (const [, key, unit] of columns) line.insertCell().textContent = num(row[key], unit);
    }
    target.replaceChildren(result);
  }

  function lists({ market_sales, demand, pipeline, market_observed_at }) {
    table(part("sales"), market_sales, [["정산", "settled", "건"], ["가구", "households", "곳"]],
      market_observed_at ? "표시 범위에 포함된 정산 기록이 없습니다." : "최근 공개 원장을 확인하지 못했습니다.");
    table(part("demand"), demand, [["예상 가구", "households", ""], ["마트 재고", "public_stock", "개"]],
      pipeline.operations === "matched"
        ? "현재 조건을 충족하는 수요 전망이 없습니다."
        : "관측 기준에 맞는 운영 전망을 확인하지 못했습니다.");
  }

  function renderDashboard(data) {
    const { village, coverage, pipeline } = data;
    facts(part("village"), [
      ["마을 관측 시각", at(village.observed_at)], ["시간대", village.part ?? unknown],
      ["날씨", village.weather ?? unknown], ["장날", yesNo(village.market_day)],
      ["월급날", yesNo(village.payday)], ["도매창", yesNo(village.restock_open, "열림", "닫힘")]
    ]);
    facts(part("coverage"), [
      ["등록 가구", num(coverage.registered, "곳")], ["장터 체류 가구", num(coverage.in_town, "곳")],
      ["공개 프로필 대조", num(coverage.matched, "곳")]
    ]);
    const decision = pipeline.operations === "matched" ? pipeline.decision : null;
    const decisionRows = [["판단", decision ? translate(statuses, decision.status) : unknown]];
    if (decision?.sku || decision?.name) {
      decisionRows.push(["검토 상품", [decision.name, decision.sku].filter(Boolean).join(" · ")]);
    }
    if (decision?.next_step) decisionRows.push(["제안된 다음 단계", translate(steps, decision.next_step)]);
    facts(part("pipeline"), [
      ["시장 관측", `원장 ${ints.format(data.through_seq)}번까지`],
      ["공개 원장 관측 시각", at(data.market_observed_at)],
      ["재고·결제", matched(pipeline.inventory)], ["운영", matched(pipeline.operations)],
      ...decisionRows, ["실행", unknown]
    ]);
    lists(data);
  }

  function renderCompact(data) {
    const [sale] = data.market_sales;
    const [forecast] = data.demand;
    const metrics = [
      ["시장 정산 상위 · 2시간", sale ? `${sale.name} · ${num(sale.settled, "건")}` : (data.market_observed_at ? "표시할 기록 없음" : unknown)],
      ["조건부 전망 · 주문 아님", forecast ? `${forecast.name} · ${num(forecast.households, "가구")}` : "표시할 전망 없음"],
      ["상품 문의", unknown]
    ];
    compact.data.replaceChildren(...metrics.map(([label, text]) => {
      const tile = element("div", undefined, "mc-summary-item");
      tile.append(element("small", label), element("strong", text));
      return tile;
    }));
  }

  function present(message, visible) {
    for (const [status, data] of [[part("status"), part("data")], [compact?.status, compact?.data]]) {
      if (status && status.textContent !== message) status.textContent = message;
      if (data) data.hidden = !visible;
    }
  }

  function hide(message) {
    clearTimeout(expiry);
    snapshot = null;
    present(message, false);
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
      const response = await fetch("/market-control/summary.json", { credentials: "same-origin", cache: "no-store" });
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
      snapshot = {
        ...data, market_sales: data.market_sales.slice().sort(by("settled")),
        demand: data.pipeline.operations === "matched" ? data.demand.slice().sort(by("households")) : []
      };
      if (dashboard) renderDashboard(snapshot);
      if (compact) renderCompact(snapshot);
      present(`관측기 출력 ${at(data.generated_at)}`, true);
      checkExpiry();
    } catch {
      if (request === latestRequest) hide("관측 요약을 불러오지 못했습니다.");
    }
  }

  filter?.addEventListener("input", () => {
    checkExpiry();
    if (snapshot) lists(snapshot);
  });
  document.addEventListener("visibilitychange", checkExpiry);
  refresh();
  setInterval(refresh, refreshMs);
})();

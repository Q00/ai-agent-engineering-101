/* Read-only presentation for the static Gate page. No SDK or market API. */
(() => {
  const FRESH_SECONDS = 300;
  const POLL_MS = 5000;
  const sections = ["shops", "ledger", "restock"];
  const labels = {
    fresh: "최근 관측",
    catching_up: "원장 동기화 중 · 정산 집계 미완료",
    stale: "유효기간 5분 초과",
    missing: "관측 자료 누락",
    failed: "최근 수집 오류",
    invalid: "자료 형식 오류",
    invalid_time: "관측 시각 오류",
    unconfirmed_round: "라운드 4 미확인",
  };
  const timeFormat = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
  });
  const numberFormat = new Intl.NumberFormat("ko-KR");
  const object = value => value !== null && typeof value === "object" && !Array.isArray(value);
  const stamp = value => Number.isFinite(value) && value > 0 && value <= 8.64e12;
  const natural = value => Number.isSafeInteger(value) && value >= 0;
  const time = value => `${timeFormat.format(value * 1000)} KST`;
  const number = value => numberFormat.format(value);
  const absent = value => value === undefined || value === null;

  function empty(summary, state) {
    const view = {summary};
    for (const key of sections) {
      view[`${key}-state`] = state;
      view[`${key}-value`] = "";
      view[`${key}-detail`] = "";
      view[`${key}-time`] = "관측: 미확인";
    }
    return view;
  }

  function sectionView(key, data, now) {
    const row = {state: "상태 미확인", value: "", detail: "", time: "관측: 미확인"};
    if (data === undefined || data === null) return {...row, state: labels.missing};
    if (!object(data)) return {...row, state: labels.invalid};
    const observed = data.observed_at;
    if (stamp(observed) && observed <= now) row.time = `관측: ${time(observed)}`;
    if (typeof data.state !== "string" || !Object.hasOwn(labels, data.state)) return row;
    row.state = labels[data.state];
    const catchingUp = data.state === "catching_up" && key === "ledger";
    if (data.state !== "fresh" && !catchingUp) return row;
    const error = state => ({...row, state: labels[state]});
    if (absent(observed)) return error("missing");
    if (!stamp(observed) || observed > now) return error("invalid_time");
    if (now - observed > FRESH_SECONDS) return error("stale");

    if (key === "shops") {
      const stock = data.own_public_stock;
      if (stock === null) row.value = "자점 공개재고 미확인";
      else {
        if (stock === undefined) return error("missing");
        if (!object(stock)) return error("invalid");
        if (absent(stock.skus) || absent(stock.units)) return error("missing");
        if (!natural(stock.skus) || !natural(stock.units)) return error("invalid");
        row.value = `고유 SKU ${number(stock.skus)}종 · 수량 ${number(stock.units)}개`;
      }
      if (natural(data.listed) && natural(data.reporting) && data.reporting <= data.listed) {
        row.detail = `공개재고 보고 ${number(data.reporting)}곳 / 상점 목록 ${number(data.listed)}곳`;
      }
    } else if (key === "ledger") {
      if (catchingUp) {
        if (natural(data.through_seq)) row.detail = `원장 ${number(data.through_seq)}번까지 수집`;
        return row;
      }
      const {through_seq: seq, market_settles_1h: total, sealed_1h: sealed} = data;
      if ([seq, total, sealed].some(absent)) return error("missing");
      if (![seq, total, sealed].every(natural) || sealed > total) return error("invalid");
      row.value = `정산 ${number(total)}건 (봉인 ${number(sealed)}건 포함)`;
      row.detail = `원장 동기화 완료 · ${number(seq)}번까지`;
    } else {
      const {open, opens_at: opens, closes_at: closes} = data;
      if ([open, opens, closes].some(absent)) return error("missing");
      if (typeof open !== "boolean" || !stamp(opens) || !stamp(closes) || opens >= closes) {
        return error("invalid");
      }
      if ((open && now >= closes) || (!open && now >= opens)) {
        row.value = "경계 통과·재확인";
      } else if (open) {
        if (now < opens) return error("invalid_time");
        row.value = "진행 중으로 관측";
        row.detail = `마감 예정: ${time(closes)}`;
      } else {
        row.value = "마감 상태로 관측";
        row.detail = `다음 개장 예정: ${time(opens)} · 마감 예정: ${time(closes)}`;
      }
    }
    return row;
  }

  function present(snapshot, now) {
    if (!object(snapshot)) return empty("스냅샷 형식 오류", labels.invalid);
    if (snapshot.database === "unavailable") return empty("관찰 DB를 읽을 수 없습니다.", "DB 조회 불가");
    if (absent(snapshot.database)) return empty("DB 상태 누락", labels.missing);
    if (snapshot.database !== "read_only") return empty("DB 상태 형식 오류", labels.invalid);
    if (snapshot.round_filter !== 4) {
      return absent(snapshot.round_filter) ? empty("라운드 정보 누락", labels.missing) :
        empty("다른 라운드 자료입니다. R4 집계를 숨겼습니다.", labels.unconfirmed_round);
    }
    const asOf = snapshot.as_of;
    if (absent(asOf)) return empty("스냅샷 갱신 시각 누락", labels.missing);
    if (!stamp(now) || !stamp(asOf) || asOf > now) {
      return empty("스냅샷 갱신 시각 오류", labels.invalid_time);
    }
    if (now - asOf > FRESH_SECONDS) {
      return empty("스냅샷 갱신이 5분을 넘었습니다.", labels.stale);
    }
    const view = {summary: `스냅샷 갱신: ${time(asOf)}`};
    for (const key of sections) {
      for (const [field, value] of Object.entries(sectionView(key, snapshot[key], now))) {
        view[`${key}-${field}`] = value;
      }
    }
    return view;
  }

  if (typeof module === "object" && module.exports) {
    module.exports = {present};
    return;
  }

  let snapshot;
  let problem = "자료를 불러오는 중입니다.";
  let clock;
  let inFlight = false;
  let suspended = false;

  // HTTP Date has second precision. Use elapsed time rather than the user's
  // wall clock when the server supplies a usable reference.
  function now() {
    return clock ? clock.seconds + (performance.now() - clock.received) / 1000 : Date.now() / 1000;
  }

  function paint() {
    const view = suspended || document.hidden ? empty("자료를 다시 확인합니다.", "미확인") :
      problem ? empty(problem, "미확인") : present(snapshot, now());
    for (const [id, text] of Object.entries(view)) {
      const element = document.getElementById(id);
      if (element.textContent !== text) element.textContent = text;
    }
  }

  async function refresh() {
    if (inFlight || suspended || document.hidden) return;
    inFlight = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), POLL_MS);
    try {
      const response = await fetch("./snapshot.json", {
        method: "GET", cache: "no-store", credentials: "same-origin", redirect: "error",
        signal: controller.signal,
      });
      const received = performance.now();
      if (!response.ok) {
        snapshot = undefined;
        problem = response.status === 401 ? "인증이 필요합니다. 기존 미니앱에서 다시 열어 주세요." :
          response.status === 404 ? "스냅샷이 아직 게시되지 않았습니다." : "스냅샷 조회 오류";
        return;
      }
      const seconds = Date.parse(response.headers.get("Date")) / 1000;
      snapshot = await response.json();
      clock = stamp(seconds) ? {seconds, received} : undefined;
      problem = "";
    } catch (error) {
      snapshot = undefined;
      problem = error?.name === "SyntaxError" ? "스냅샷 형식 오류" : "연결 오류로 스냅샷을 읽을 수 없습니다.";
    } finally {
      clearTimeout(timeout);
      inFlight = false;
      paint();
    }
  }

  function suspend() {
    suspended = true;
    snapshot = undefined;
    problem = "자료를 다시 확인합니다.";
    paint();
  }

  function resume() {
    suspended = false;
    paint();
    void refresh();
  }

  window.addEventListener("pagehide", suspend);
  window.addEventListener("pageshow", resume);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) suspend();
    else resume();
  });
  setInterval(paint, 1000);
  setInterval(refresh, POLL_MS);
  void refresh();
})();

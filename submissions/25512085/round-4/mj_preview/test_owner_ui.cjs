// Offline only: execute the production script with a mocked DOM, clock and fetch.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const {parseArgs} = require("node:util");
const root = path.join(__dirname, "../app/mj-observation");
const script = fs.readFileSync(path.join(root, "view.js"), "utf8");
const html = fs.readFileSync(path.join(root, "index.html"), "utf8");
const {present} = require(path.join(root, "view.js"));
const now = 1795560000;

function fixture() {
  return {
    as_of: now, round_filter: 4, database: "read_only",
    shops: {state: "fresh", observed_at: now, listed: 12, reporting: 6, own_public_stock: {skus: 2, units: 15}},
    ledger: {state: "fresh", observed_at: now, through_seq: 21, market_settles_1h: 3, sealed_1h: 1},
    restock: {state: "fresh", observed_at: now, open: true, opens_at: now - 10, closes_at: now + 10},
  };
}

function valuesHidden(view) {
  for (const section of ["shops", "ledger", "restock"]) {
    assert.equal(view[`${section}-value`], "");
    assert.equal(view[`${section}-detail`], "");
  }
}

function page({wall = now, fetcher}) {
  const elements = Object.fromEntries(Array.from(html.matchAll(/\bid="([^"]+)"/g),
    ([, id]) => [id, Object.seal({textContent: ""})]));
  const events = new Map();
  const calls = [];
  const intervals = new Map();
  const timers = new Map();
  let ms = 0, timer = 0, wallMs = wall * 1000;
  class LocalDate extends Date {
    static now() { return wallMs; }
  }
  const document = {
    hidden: false, getElementById: id => elements[id],
    addEventListener: (name, fn) => events.set(name, fn),
  };
  vm.runInNewContext(script, {
    window: {addEventListener: (name, fn) => events.set(name, fn)}, document,
    Date: LocalDate, performance: {now: () => ms}, AbortController,
    setTimeout: (fn, delay) => { timers.set(++timer, {fn, at: ms + delay}); return timer; },
    clearTimeout: id => timers.delete(id),
    setInterval: (fn, delay) => { assert(!intervals.has(delay)); intervals.set(delay, fn); },
    fetch: (url, options) => {
      assert.equal(url, "./snapshot.json");
      assert.equal(options.method, "GET");
      assert.equal(options.cache, "no-store");
      assert.equal(options.credentials, "same-origin");
      assert.equal(options.redirect, "error");
      calls.push(url);
      return fetcher(options.signal, calls.length);
    },
  });
  return {
    calls,
    read: () => Object.fromEntries(Object.entries(elements).map(([id, e]) => [id, e.textContent])),
    tick: delay => intervals.get(delay)(),
    advance: elapsed => {
      ms += elapsed * 1000;
      wallMs += elapsed * 1000;
      for (const [id, pending] of timers) {
        if (pending.at <= ms) { timers.delete(id); pending.fn(); }
      }
    },
    event: name => events.get(name)(),
    visibility: hidden => { document.hidden = hidden; events.get("visibilitychange")(); },
  };
}

const flush = () => new Promise(resolve => setImmediate(resolve));
const response = (data, date, status = 200) => new Response(JSON.stringify(data), {
  status, headers: date === undefined ? {} : {Date: date},
});
const serverDate = epoch => new Date(epoch * 1000).toUTCString();

async function renderFixture(values) {
  const epoch = Number(values.now);
  assert(values.fixture && Number.isFinite(epoch) && epoch > 0, "usage: --fixture <json> --now <epoch>");
  const snapshot = JSON.parse(fs.readFileSync(values.fixture, "utf8"));
  const ui = page({wall: epoch, fetcher: () => response(snapshot)});
  await flush();
  const actual = ui.read();
  const expected = present(snapshot, epoch);
  for (const [id, value] of Object.entries(expected)) assert.equal(actual[id], value, id);
  assert.equal(ui.calls.length, 1);
  console.log(JSON.stringify(expected, null, 2));
}

if (process.argv.length > 2) {
  const {values} = parseArgs({options: {fixture: {type: "string"}, now: {type: "string"}}});
  renderFixture(values).catch(error => { console.error(error); process.exitCode = 1; });
} else {
  test("static read-only page wires only its local script and existing miniapp link", () => {
    assert.match(html, /<html lang="ko">/);
    assert.match(html, /<title>점주 보조조회<\/title>/);
    assert.match(html, /<a href="\/">/);
    assert.match(html, /자점 매출이 아닙니다/);
    assert.equal((html.match(/관측 후 5분만 유효/g) || []).length, 3);
    assert.deepEqual(html.match(/<script\b[^>]*>/g), ['<script src="./view.js" defer>']);
    assert.doesNotMatch(script, /\.offer\b|innerHTML|insertAdjacentHTML|\/api\//);
  });

  test("fresh aggregates, true zero vs null, and ledger progress without partial counts", () => {
    const sample = fixture();
    let view = present(sample, now);
    assert.equal(view["shops-value"], "고유 SKU 2종 · 수량 15개");
    assert.equal(view["shops-detail"], "공개재고 보고 6곳 / 상점 목록 12곳");
    assert.equal(view["ledger-value"], "정산 3건 (봉인 1건 포함)");
    assert.match(view["ledger-detail"], /동기화 완료.*21번/);
    assert.equal(view["restock-value"], "진행 중으로 관측");
    for (const section of ["shops", "ledger", "restock"]) assert.match(view[`${section}-time`], / KST$/);

    sample.shops.own_public_stock = null;
    assert.equal(present(sample, now)["shops-value"], "자점 공개재고 미확인");
    sample.shops.own_public_stock = {skus: 0, units: 0};
    sample.ledger.market_settles_1h = sample.ledger.sealed_1h = 0;
    view = present(sample, now);
    assert.equal(view["shops-value"], "고유 SKU 0종 · 수량 0개");
    assert.equal(view["ledger-value"], "정산 0건 (봉인 0건 포함)");

    sample.ledger.state = "catching_up";
    view = present(sample, now);
    assert.match(view["ledger-state"], /동기화 중.*미완료/);
    assert.equal(view["ledger-value"], "");
    assert.match(view["ledger-detail"], /21번까지 수집/);
    sample.ledger.observed_at -= 301;
    view = present(sample, now);
    assert.match(view["ledger-state"], /5분 초과/);
    assert.equal(view["ledger-detail"], "");
  });

  test("top-level and per-section expiry, invalid time, missing and failed states hide values", () => {
    const sample = fixture();
    assert.match(present(sample, now + 300)["shops-value"], /15개/);
    valuesHidden(present(sample, now + 300.001));
    for (const asOf of [0, NaN, now + 1, "1795560000"]) {
      const view = present({...sample, as_of: asOf}, now);
      assert.match(view.summary, /시각 오류/);
      valuesHidden(view);
    }
    assert.match(present({...sample, as_of: undefined}, now).summary, /시각 누락/);
    assert.match(present({...sample, database: "unavailable"}, now).summary, /DB를 읽을 수 없습니다/);
    assert.match(present({...sample, round_filter: 3}, now).summary, /다른 라운드/);
    assert.match(present({...sample, round_filter: undefined}, now).summary, /라운드 정보 누락/);
    valuesHidden(present({...sample, database: "unavailable"}, now));
    valuesHidden(present({...sample, round_filter: 3}, now));
    for (const [state, text] of Object.entries({
      stale: /5분 초과/, missing: /누락/, failed: /수집 오류/, invalid: /형식 오류/,
      invalid_time: /시각 오류/, unconfirmed_round: /라운드 4 미확인/,
    })) {
      const view = present({...sample, shops: {...sample.shops, state}}, now);
      assert.match(view["shops-state"], text);
      assert.equal(view["shops-value"], "");
    }
    for (const observed_at of [0, NaN, now + 1]) {
      const view = present({...sample, shops: {...sample.shops, observed_at}}, now);
      assert.match(view["shops-state"], /시각 오류/);
      assert.equal(view["shops-value"], "");
    }
    assert.match(present({...sample, shops: {}}, now)["shops-state"], /상태 미확인/);
    assert.match(present({...sample, shops: undefined}, now)["shops-state"], /누락/);
    assert.match(present({...sample, shops: {...sample.shops, observed_at: now - 301}}, now)["shops-state"], /5분 초과/);
    delete sample.shops.own_public_stock;
    assert.match(present(sample, now)["shops-state"], /누락/);
  });

  test("a wholesale boundary is not a fresh claim that the window opened or closed", () => {
    const sample = fixture();
    assert.match(present(sample, now)["restock-detail"], /마감 예정: .* KST/);
    assert.equal(present(sample, now + 10)["restock-value"], "경계 통과·재확인");
    sample.restock = {state: "fresh", observed_at: now, open: false, opens_at: now + 20, closes_at: now + 30};
    assert.match(present(sample, now)["restock-value"], /마감 상태/);
    assert.match(present(sample, now)["restock-detail"], /다음 개장 예정: .* KST/);
    assert.equal(present(sample, now + 20)["restock-value"], "경계 통과·재확인");
    assert.equal(present(sample, now + 20)["restock-detail"], "");
  });

  test("HTTP Date wins over device wall clock and numbers expire even during a hung refresh", async () => {
    const sample = fixture();
    sample.as_of -= 299;
    sample.shops.observed_at -= 299;
    sample.ledger.observed_at -= 299;
    sample.restock.observed_at -= 299;
    const ui = page({
      wall: now + 10000,
      fetcher: (signal, count) => count === 1 ? response(sample, serverDate(now)) :
        new Promise((_, reject) => signal.addEventListener("abort", () => reject(new Error("timed out")))),
    });
    await flush();
    assert.match(ui.read()["shops-value"], /15개/);
    void ui.tick(5000);
    assert.equal(ui.calls.length, 2);
    ui.advance(1);
    ui.tick(1000);
    assert.match(ui.read()["shops-value"], /15개/);
    ui.advance(1);
    ui.tick(1000);
    assert.match(ui.read().summary, /5분을 넘었습니다/);
    valuesHidden(ui.read());
    ui.advance(3);
    await flush();
    assert.match(ui.read().summary, /연결 오류/);
  });

  test("window restore and visibility resume start hidden and reject expired/future snapshots", async () => {
    const sample = fixture();
    const ui = page({fetcher: (_, count) => response(sample, count === 1 ? "bad date" : serverDate(now + 301))});
    await flush();
    assert.match(ui.read()["shops-value"], /15개/);
    ui.event("pagehide");
    valuesHidden(ui.read());
    ui.advance(301);
    ui.event("pageshow");
    valuesHidden(ui.read());
    await flush();
    assert.match(ui.read().summary, /5분을 넘었습니다/);
    valuesHidden(ui.read());
    sample.as_of = now + 302;
    ui.visibility(true);
    ui.visibility(false);
    await flush();
    assert.match(ui.read().summary, /시각 오류/);
    valuesHidden(ui.read());
  });

  test("an unchanged snapshot stays expired even if the Gate continues returning HTTP 200", async () => {
    const sample = fixture();
    const ui = page({fetcher: (_, count) => response(sample, serverDate(now + 305 * (count - 1)))});
    await flush();
    assert.match(ui.read()["shops-value"], /15개/);
    ui.advance(305);
    await ui.tick(5000);
    assert.equal(ui.calls.length, 2);
    assert.match(ui.read().summary, /5분을 넘었습니다/);
    valuesHidden(ui.read());
  });

  test("401, 404, other HTTP errors, invalid JSON and network rejection clear previous numbers", async () => {
    const failures = [
      [() => response(fixture(), undefined, 401), /인증이 필요/],
      [() => response(fixture(), undefined, 404), /아직 게시되지/],
      [() => response(fixture(), undefined, 500), /조회 오류/],
      [() => new Response("{invalid"), /형식 오류/],
      [() => Promise.reject(new Error("OPAQUE_NETWORK_TEXT")), /연결 오류/],
    ];
    for (const [failure, label] of failures) {
      const ui = page({fetcher: (_, count) => count === 1 ? response(fixture()) : failure()});
      await flush();
      assert.match(ui.read()["shops-value"], /15개/);
      await ui.tick(5000);
      valuesHidden(ui.read());
      assert.match(ui.read().summary, label);
      assert.doesNotMatch(JSON.stringify(ui.read()), /OPAQUE_NETWORK_TEXT/);
    }
  });

  test("opaque extra fields and non-allowlisted content never reach textContent", async () => {
    const sample = fixture();
    const secret = "<img src=x onerror=OPAQUE_PRIVATE_TEXT>";
    sample.source = secret;
    sample.shops.names = [secret];
    sample.ledger.state = secret;
    sample.ledger.raw = secret;
    sample.restock.open = secret;
    const ui = page({fetcher: () => response(sample)});
    await flush();
    const view = ui.read();
    assert.match(view["shops-value"], /15개/);
    assert.match(view["ledger-state"], /미확인/);
    assert.match(view["restock-state"], /형식 오류/);
    assert.doesNotMatch(JSON.stringify(view), /OPAQUE_PRIVATE_TEXT|<img/);
    assert.equal(ui.calls.length, 1);
  });
}

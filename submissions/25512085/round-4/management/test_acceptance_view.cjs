const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ui = path.resolve(__dirname, "../app/shop-management/approval-review");
const html = fs.readFileSync(path.join(ui, "index.html"), "utf8");
const js = fs.readFileSync(path.join(ui, "queue.js"), "utf8");
const now = 1_800_000_000;
const request = {id: "a".repeat(64), created: now - 10, base_version: 11, basic: 5, extra: 4, trials: 3};
const queue = {schema: 1, checked_at: now, items: [request]};
const settle = () => new Promise(resolve => setImmediate(resolve));

function start(initial = queue, {code = 200, date = now, hidden = false, delayBody} = {}) {
  const reads = [];
  const listeners = {};
  const timers = new Map();
  const element = () => ({
    text: "", writes: 0,
    get textContent() { return this.text; },
    set textContent(value) { this.text = value; this.writes++; },
  });
  const els = Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m => [m[1], element()]));
  els.request.hidden = /id="request" hidden/.test(html);
  const document = {hidden, getElementById: id => els[id], addEventListener: (event, fn) => { listeners[event] = fn; }};
  let feed = initial, mono = 5_000, seq = 0, bodies = 0, interval;
  vm.runInNewContext(js, {
    document, window: {addEventListener: document.addEventListener}, AbortController,
    performance: {now: () => mono}, Date,
    setTimeout(fn, ms) { timers.set(++seq, {fn, at: mono + ms}); return seq; },
    clearTimeout(id) { timers.delete(id); },
    setInterval(fn, ms) { assert.equal(ms, 30_000); interval = fn; },
    fetch: async (url, {signal, ...opts}) => {
      assert.ok(signal instanceof AbortSignal);
      reads.push([url, opts]);
      if (feed instanceof Error) throw feed;
      return {ok: code === 200, status: code, headers: {
        get(name) { assert.equal(name, "Date"); return typeof date === "number" ? new Date(date * 1_000).toUTCString() : date; },
      }, async json() { bodies++; return delayBody ? delayBody : feed; }};
    },
  });
  return {
    els, reads, listeners, document, interval,
    get bodies() { return bodies; },
    next(value, stamp = now, status = 200) { feed = value; date = stamp; code = status; },
    move(ms, tick = true) {
      mono += ms;
      if (tick) for (const [id, {fn, at}] of timers) if (at <= mono) { timers.delete(id); fn(); }
    },
  };
}

test("authenticated same-origin GET and idempotent fixed single card", async () => {
  const app = start();
  await settle();
  assert.deepEqual(app.reads, [["./data/queue.json", {
    method: "GET", mode: "same-origin", credentials: "same-origin", cache: "no-store", redirect: "error",
  }]]);
  assert.equal(app.els.request.hidden, false);
  assert.equal(app.els["request-id"].textContent, request.id);
  assert.match(app.els.status.textContent, /요청 1건/);
  app.listeners.pageshow();
  app.interval();
  await settle();
  assert.equal(app.reads.length, 2);
  assert.equal(app.els["request-id"].writes, 1);
  assert.equal(app.els.status.writes, 1);
  app.next({...queue, items: [{...request, id: "b".repeat(64)}]});
  app.interval();
  await settle();
  assert.equal(app.els["request-id"].writes, 2);
  assert.equal(app.els.request.hidden, false);
  assert.equal((html.match(/id="request"/g) || []).length, 1);
});

test("verified zero, missing, unauthorized, stale and unreachable are distinct", async () => {
  for (const [value, options, message] of [
    [{...queue, items: []}, {}, /0건/],
    [queue, {code: 404}, /없습니다/],
    [queue, {code: 401}, /열 수 없습니다/],
    [queue, {date: now + 601}, /만료/],
    [new Error("offline"), {}, /열 수 없습니다/],
  ]) {
    const app = start(value, options);
    await settle();
    assert.equal(app.els.request.hidden, true);
    assert.equal(app.els["request-id"].textContent, "");
    assert.match(app.els.status.textContent, message);
    if (options.code) assert.equal(app.bodies, 0);
  }
});

test("expiry is monotonic and clears the same card without an HTTP response", async () => {
  const app = start(queue, {date: now + 599});
  await settle();
  app.move(999);
  assert.equal(app.els.request.hidden, false);
  app.move(1);
  assert.equal(app.els.request.hidden, true);
  assert.equal(app.els["request-id"].textContent, "");
  assert.match(app.els.status.textContent, /만료/);
  assert.equal(app.reads.length, 1);
  app.interval(); // Same HTTP Date and snapshot cannot make it visible again.
  await settle();
  assert.equal(app.reads.length, 2);
  assert.equal(app.els.request.hidden, true);
  assert.match(app.els.status.textContent, /만료/);
});

test("visibility catches throttled expiry; a slow body does not renew the clock", async () => {
  const app = start(queue, {date: now + 599});
  await settle();
  app.document.hidden = true;
  app.move(1000, false);
  app.listeners.visibilitychange();
  assert.equal(app.els.request.hidden, true);
  assert.equal(app.reads.length, 1);
  app.document.hidden = false;
  app.next({...queue, checked_at: now + 600}, now + 600);
  app.listeners.visibilitychange();
  await settle();
  assert.equal(app.els.request.hidden, false);

  let send;
  const slow = start(queue, {date: now + 599, delayBody: new Promise(resolve => { send = resolve; })});
  await settle();
  slow.move(1001);
  send(queue);
  await settle();
  assert.equal(slow.els.request.hidden, true);
  assert.match(slow.els.status.textContent, /만료/);
});

test("reject all unprojected, failed, future or malformed data without displaying it", async () => {
  for (const [value, options] of [
    [queue, {date: null}], [queue, {date: "2027-01-15"}], [queue, {date: now - 1}],
    ...[
      {}, null, {...queue, schema: "1"}, {...queue, checked_at: 1.1}, {...queue, checked_at: Infinity},
      {...queue, items: {}}, {...queue, items: [request, request]}, {...queue, private: "PRIVATE"},
      {schema: 1, updated: now, state: "compared_pass", candidate: request.id}, // legacy report
      ...[
        null, {...request, id: "<img src=x onerror=alert(1)>PRIVATE"},
        {...request, id: request.id.slice(1) + "\n"}, {...request, id: request.id.toUpperCase()},
        {...request, created: now + 1}, {...request, created: -1}, {...request, base_version: "11"},
        {...request, basic: 4}, {...request, extra: 3}, {...request, trials: 2}, {...request, state: "hold"},
      ].map(item => ({...queue, items: [item]})),
    ].map(value => [value, {}]),
  ]) {
    const app = start(value, options);
    await settle();
    assert.equal(app.els.request.hidden, true);
    assert.equal(app.els["request-id"].textContent, "");
    assert.match(app.els.status.textContent, /확인할 수 없습니다/);
    assert.doesNotMatch(JSON.stringify(app.els), /PRIVATE/);
  }
});

test("only back navigation and the parent keeps the historical links", () => {
  assert.match(html, /점장 승인 검토 요청/);
  assert.match(html, /운영에 반영하거나 손님에게 전송하지 않습니다/);
  assert.deepEqual([...html.matchAll(/<a href="([^"]+)"/g)].map(m => m[1]), ["../index.html"]);
  assert.doesNotMatch(html, /<(button|form)\b/);
  assert.doesNotMatch(js, /innerHTML|insertAdjacentHTML|\/api\//);
  const parent = fs.readFileSync(path.join(ui, "../index.html"), "utf8");
  for (const link of ["approval-review/index.html", "experiments/index.html", "experiments/owner-review-20261125-01.html"]) {
    assert.equal(parent.split(`href="./${link}"`).length, 2);
  }
});

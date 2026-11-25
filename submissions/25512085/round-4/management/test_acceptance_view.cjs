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
const watermark = {schema: 1, serial: "0".repeat(32), verified_ms: now * 1000 - 30_000, id: null};
const proof = {schema: 1, serial: "b".repeat(32), verified_ms: now * 1000, id: request.id};
const trigger = {schema: 1};
const settle = () => new Promise(resolve => setImmediate(resolve));
const url = name => `./data/${name}.json`;
const options = {method: "GET", mode: "same-origin", credentials: "same-origin", cache: "no-store", redirect: "error"};

function start(script, hidden = false) {
  const reads = [];
  const listeners = {};
  const timers = new Map();
  const element = () => ({textContent: ""});
  const els = Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m => [m[1], element()]));
  els.request.hidden = /id="request" hidden/.test(html);
  const document = {hidden, getElementById: id => els[id], addEventListener: (event, fn) => { listeners[event] = fn; }};
  let mono = 0, seq = 0, interval;
  vm.runInNewContext(js, {
    document, window: {addEventListener: document.addEventListener}, AbortController,
    performance: {now: () => mono}, Date, Uint8Array, TextDecoder,
    setTimeout(fn, ms) { timers.set(++seq, {fn, at: mono + ms}); return seq; },
    clearTimeout(id) { timers.delete(id); },
    setInterval(fn, ms) { assert.equal(ms, 8000); interval = fn; },
    fetch: async (endpoint, {signal, ...opts}) => {
      assert.ok(signal instanceof AbortSignal);
      reads.push({endpoint, opts, signal});
      assert.deepEqual(opts, options);
      assert.ok(script.length, `unexpected ${endpoint}`);
      const [name, body, {code = 200, date = now + Math.floor(mono / 1000), raw} = {}] = script.shift();
      assert.equal(endpoint, url(name));
      if (body instanceof Error) throw body;
      const value = await body;
      return {
        status: code,
        headers: {get(key) {
          assert.equal(key, "Date");
          return typeof date === "number" ? new Date(date * 1_000).toUTCString() : date;
        }},
        body: new ReadableStream({start(stream) {
          stream.enqueue(new TextEncoder().encode(raw ?? JSON.stringify(value)));
          stream.close();
        }}, {highWaterMark: 0}),
      };
    },
  });
  return {
    els, reads, listeners, document, interval,
    advance(ms, tick = true) {
      mono += ms;
      if (tick) for (const [id, {fn, at}] of timers) if (at <= mono) { timers.delete(id); fn(); }
    },
  };
}

const sequence = last => [["queue", queue], ["attest", watermark], ["check", trigger], ["attest", last]];
const endpoints = app => app.reads.map(x => x.endpoint);

function hidden(app, message) {
  assert.equal(app.els.request.hidden, true);
  assert.equal(app.els["request-id"].textContent, "");
  assert.match(app.els.status.textContent, message);
}

test("one static card is hidden until authenticated GET queue → watermark → check → distinct proof", async () => {
  let send;
  const delayed = new Promise(resolve => { send = resolve; });
  const app = start(sequence(delayed));
  await settle();
  assert.deepEqual(endpoints(app), ["queue", "attest", "check", "attest"].map(url));
  hidden(app, /확인 중/);
  send(proof);
  await settle();
  assert.equal(app.els.request.hidden, false);
  assert.equal(app.els["request-id"].textContent, request.id);
  assert.match(app.els.status.textContent, /요청 1건/);
  assert.equal((html.match(/id="request"/g) || []).length, 1);
});

test("zero, missing, unauthorized, stale and offline never read attest or trigger check", async () => {
  for (const [entry, message] of [
    [["queue", {...queue, items: []}], /0건/],
    [["queue", queue, {code: 404}], /없습니다/],
    [["queue", queue, {code: 401}], /열 수 없습니다/],
    [["queue", queue, {date: now + 601}], /만료/],
    [["queue", new Error("offline")], /열 수 없습니다/],
  ]) {
    const app = start([entry]);
    await settle();
    hidden(app, message);
    assert.deepEqual(endpoints(app), [url("queue")]);
  }
});

test("missing or malformed watermark fails closed before opening the trigger", async () => {
  for (const [value, config] of [
    [watermark, {code: 404}], [watermark, {date: null}], [watermark, {raw: " ".repeat(257)}],
    [{...watermark, schema: "1"}], [{...watermark, serial: "0".repeat(31)}],
    [{...watermark, verified_ms: 1.25}], [{...watermark, verified_ms: proof.verified_ms + 2000}],
    [{...watermark, id: "PRIVATE"}], [{...watermark, extra: "PRIVATE"}],
  ]) {
    const app = start([["queue", queue], ["attest", value, config]]);
    await settle();
    hidden(app, /확인 필요/);
    assert.deepEqual(endpoints(app), ["queue", "attest"].map(url));
  }
});

test("trigger is a capped static schema-1 response; errors never produce a card", async () => {
  for (const [value, config] of [
    [{schema: 1, token: "PRIVATE"}], [trigger, {raw: " ".repeat(65)}], [trigger, {code: 302}],
    [trigger, {code: 403}], [trigger, {raw: "{"}], [trigger, {date: "bad"}],
  ]) {
    const app = start([["queue", queue], ["attest", watermark], ["check", value, config]]);
    await settle();
    hidden(app, /확인 필요/);
    assert.deepEqual(endpoints(app), ["queue", "attest", "check"].map(url));
  }
});

test("changed serial is not enough: null or changed ID, stale/future proof and invalid fields fail closed", async () => {
  for (const last of [
    {...proof, id: null}, {...proof, id: "d".repeat(64)}, {...proof, verified_ms: watermark.verified_ms - 1},
    {...proof, verified_ms: proof.verified_ms - 2_000}, {...proof, verified_ms: proof.verified_ms + 2_000},
    {...proof, serial: proof.serial.toUpperCase()}, {...proof, verified_ms: "1800000000000"},
    {...proof, extra: "PRIVATE"},
  ]) {
    const app = start(sequence(last));
    await settle();
    hidden(app, /확인 필요/);
    assert.deepEqual(endpoints(app), ["queue", "attest", "check", "attest"].map(url));
    assert.doesNotMatch(JSON.stringify(app.els), /PRIVATE/);
  }
});

test("unchanged watermark retries without re-opening check; stopped or hung verifier times out", async () => {
  const app = start([...sequence(watermark), ["attest", proof]]);
  await settle();
  hidden(app, /확인 중/);
  app.advance(150);
  await settle();
  assert.equal(app.els.request.hidden, false);
  assert.equal(endpoints(app).filter(x => x === url("check")).length, 1);
  for (const last of [watermark, new Promise(() => {})]) {
    const stopped = start(sequence(last));
    await settle();
    stopped.advance(2000);
    await settle();
    hidden(stopped, /확인 필요/);
    assert.equal(stopped.reads.length, 4);
    assert.ok(stopped.reads.every(x => x.signal.aborted));
  }
});

test("renewal hides the card before any GET and no card returns with only the old serial", async () => {
  const app = start([
    ...sequence(proof), ["queue", queue], ["attest", proof], ["check", trigger], ["attest", proof],
  ]);
  await settle();
  assert.equal(app.els.request.hidden, false);
  app.advance(8000, false);
  app.interval();
  hidden(app, /확인 중/);
  await settle();
  app.advance(2000);
  await settle();
  hidden(app, /확인 필요/);
});

test("same ID can renew with a newly verified serial without adding a second card", async () => {
  let send;
  const delayed = new Promise(resolve => { send = resolve; });
  const app = start([
    ...sequence(proof), ["queue", queue], ["attest", proof], ["check", trigger], ["attest", delayed],
  ]);
  await settle();
  const card = app.els.request;
  app.advance(8000, false);
  app.interval();
  hidden(app, /확인 중/);
  await settle();
  send({...proof, serial: "c".repeat(32), verified_ms: proof.verified_ms + 8000});
  await settle();
  assert.equal(app.els.request, card);
  assert.equal(card.hidden, false);
  assert.equal(app.els["request-id"].textContent, request.id);
  app.advance(2000);
  assert.equal(card.hidden, false);
});

test("proof TTL and earlier queue TTL clear the card without a network response", async () => {
  for (const age of [0, 599]) {
    const app = start([
      ["queue", {...queue, checked_at: now - age, items: [{...request, created: now - age}]}],
      ...sequence(proof).slice(1),
    ]);
    await settle();
    const ttl = age ? 1000 : 10_000;
    app.advance(ttl - 1);
    assert.equal(app.els.request.hidden, false);
    app.advance(1);
    hidden(app, /확인 필요/);
    assert.equal(app.reads.length, 4);
  }
});

test("visibility clears synchronously and discards late results from the aborted generation", async () => {
  let send;
  const delayed = new Promise(resolve => { send = resolve; });
  const app = start([...sequence(delayed), ...sequence(proof)]);
  await settle();
  app.document.hidden = true;
  app.listeners.visibilitychange();
  hidden(app, /확인 필요/);
  send(proof);
  await settle();
  hidden(app, /확인 필요/);
  app.document.hidden = false;
  app.listeners.visibilitychange();
  await settle();
  assert.equal(app.els.request.hidden, false);
  app.listeners.pagehide();
  hidden(app, /확인 필요/);
});

test("reject non-projected, failed, future or malformed queue data before any verifier request", async () => {
  for (const [value, config] of [
    [queue, {date: null}], [queue, {date: "2027-01-15"}], [queue, {date: now - 1}],
    ...[
      {}, null, {...queue, schema: "1"}, {...queue, checked_at: 1.1}, {...queue, checked_at: Infinity},
      {...queue, items: {}}, {...queue, items: [request, request]}, {...queue, private: "PRIVATE"},
      {schema: 1, updated: now, state: "compared_pass", candidate: request.id},
      ...[
        null, {...request, id: "<img src=x onerror=alert(1)>PRIVATE"},
        {...request, id: request.id.slice(1) + "\n"}, {...request, id: request.id.toUpperCase()},
        {...request, created: now + 1}, {...request, created: -1}, {...request, base_version: "11"},
        {...request, basic: 4}, {...request, extra: 3}, {...request, trials: 2}, {...request, state: "hold"},
      ].map(item => ({...queue, items: [item]})),
    ].map(value => [value]),
  ]) {
    const app = start([["queue", value, config]]);
    await settle();
    hidden(app, /확인할 수 없습니다/);
    assert.deepEqual(endpoints(app), [url("queue")]);
    assert.doesNotMatch(JSON.stringify(app.els), /PRIVATE/);
  }
});

test("only back navigation and the parent keeps the historical links", () => {
  assert.match(html, /점장 승인 검토 요청/);
  assert.match(html, /운영에 반영하거나 손님에게 전송하지 않습니다/);
  assert.deepEqual([...html.matchAll(/<a href="([^"]+)"/g)].map(m => m[1]), ["../index.html"]);
  assert.doesNotMatch(html, /<(button|form)\b/);
  assert.doesNotMatch(js, /innerHTML|insertAdjacentHTML|\/api\/|POST/);
  const parent = fs.readFileSync(path.join(ui, "../index.html"), "utf8");
  for (const link of ["approval-review/index.html", "experiments/index.html", "experiments/owner-review-20261125-01.html"]) {
    assert.equal(parent.split(`href="./${link}"`).length, 2);
  }
});

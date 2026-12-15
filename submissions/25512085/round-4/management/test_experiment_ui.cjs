const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ui = path.resolve(__dirname, "../app/shop-management/experiments");
const html = fs.readFileSync(path.join(ui, "index.html"), "utf8");
const js = fs.readFileSync(path.join(ui, "compare.js"), "utf8");
const updated = 1_800_000_000;
const before = {normal: "pass", late_retry: "fail", replay: "fail",
  independent: "pass", changed_request: "unverified"};
const baseline = "a".repeat(64);
const candidate = "b".repeat(64);
const feed = {
  schema: 1, updated, state: "compared_pass", suite: "onjongil-sales-reservation-v1",
  baseline, candidate, before, after: Object.fromEntries(Object.keys(before).map(id => [id, "pass"])),
  model: "gpt-6.2-sol", effort: "medium", called: true, applied: false,
};

async function start(report, status = 200, failure = "") {
  const reads = [];
  const element = () => ({textContent: "", hidden: false, children: [], append(x) { this.children.push(x); }});
  const els = Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m => [m[1], element()]));
  els.report.hidden = /id="report" hidden/.test(html);
  const document = {getElementById: id => els[id], createElement: element};
  let bodies = 0;
  vm.runInNewContext(js, {
    document, Intl, Date: {now: () => (updated + 15_000) * 1_000},
    fetch: async (url, opts) => {
      reads.push([url, {...opts}]);
      if (failure === "fetch") throw new Error("offline");
      return {ok: status === 200, json: async () => {
        bodies++;
        if (failure === "json") throw new SyntaxError("invalid JSON");
        return report;
      }};
    },
  });
  await new Promise(resolve => setImmediate(resolve));
  return {els, reads, bodies};
}

test("one read-only request and clearly historical results with each fixed case", async () => {
  const {els, reads} = await start(feed);
  assert.deepEqual(reads, [["./data/report.json", {
    method: "GET", mode: "same-origin", credentials: "same-origin", cache: "no-store", redirect: "error",
  }]]);
  assert.equal(els.report.hidden, false);
  assert.match(els.status.textContent, /과거/);
  assert.match(els.observed.textContent, /한국 표준시 · 열람 시점 기준 250분 전/);
  assert.match(els.model.textContent, /gpt-6\.2-sol.*medium.*성공을 뜻하지 않습니다/);
  assert.equal(els.baseline.textContent, baseline);
  assert.equal(els.candidate.textContent, candidate);
  const rows = els.cases.children.map(row => row.children.map(cell => cell.textContent));
  assert.equal(rows.length, 5);
  for (const [i, label] of [/정상 구매.*첫 요청/, /늦은 재시도.*\+81초/, /재전송.*\+1초/,
    /독립 구매.*\+1초/, /상품 변경.*\+1초/].entries()) {
    assert.match(rows[i][0], label);
    assert.equal(rows[i][1], ["통과", "실패", "실패", "통과", "미검증"][i]);
    assert.equal(rows[i][2], "통과");
  }
  assert.match(html, /모의 조건·결과, 운영 미반영/);
  assert.match(html, /배포를 뜻하지 않습니다/);
});

test("an empty candidate phase does not invent results or model success", async () => {
  const {els} = await start({
    ...feed, state: "wait_advice", baseline: null, candidate: null,
    after: {}, model: null, effort: null, called: false,
  });
  assert.equal(els.report.hidden, false);
  assert.equal(els.model.textContent, "호출 기록 없음");
  assert.equal(els.candidate.textContent, "미기록");
  assert.ok(els.cases.children.every(row => row.children[2].textContent === "기록 없음"));
});

test("unauthorized, invalid, or unavailable responses show no report data", async () => {
  const invalid = [
    [{...feed}, 401], [{...feed}, 403], [{...feed}, 404],
    [feed, 200, "fetch"], [feed, 200, "json"],
    ...[
      null, {...feed, schema: 2}, {...feed, updated: 1.25}, {...feed, updated: Infinity},
      {...feed, applied: true}, {...feed, candidate: candidate + "\n"},
      {...feed, called: 1}, {...feed, model: "PRIVATE"}, {...feed, effort: "PRIVATE"},
      {...feed, state: "__proto__"}, {...feed, state: "PRIVATE"}, {...feed, suite: []},
      {...feed, before: {...before, normal: "constructor"}}, {...feed, before: {}},
      {...feed, after: {normal: "pass"}}, {...feed, extra: "PRIVATE"},
    ].map(report => [report, 200]),
  ];
  for (const args of invalid) {
    const {els, bodies} = await start(...args);
    assert.equal(els.report.hidden, true);
    assert.equal(els.candidate.textContent, "");
    assert.equal(els.cases.children.length, 0);
    assert.match(els.status.textContent, /열 수 없습니다/);
    if (args[1] !== 200) assert.equal(bodies, 0);
  }
});

test("unknown suite strings never become markup or visible report text; only navigation is back", async () => {
  const {els} = await start({...feed, suite: "<img src=x onerror=alert(1)>PRIVATE"});
  assert.equal(els.suite.textContent, "비교 묶음 이름 미확인");
  assert.doesNotMatch(JSON.stringify(els), /PRIVATE/);
  assert.deepEqual([...html.matchAll(/<a href="([^"]+)"/g)].map(m => m[1]), ["../index.html"]);
  const parent = fs.readFileSync(path.join(ui, "../index.html"), "utf8");
  assert.equal([...parent.matchAll(/href="\.\/experiments\/index\.html"/g)].length, 1);
  assert.doesNotMatch(html, /<(button|form)\b/);
  assert.doesNotMatch(js, /innerHTML|insertAdjacentHTML|\/api\//);
});

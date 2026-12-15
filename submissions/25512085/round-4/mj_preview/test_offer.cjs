// Local VM for the page script: user consent and the *real* JS SDK response shape.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const code = fs.readFileSync(path.join(__dirname, "offer.js"), "utf8");
(async () => {
  for (const accepted of [true, false]) {
    let click, handler, count = 0, reads = 0;
    const button = {addEventListener: (event, fn) => { assert.equal(event, "click"); click = fn; }};
    const status = {};
    vm.runInNewContext(code, {
      document: {getElementById: id => id === "mj-offer" ? button : status},
      miniapp: {offer: async (name, desc, fn) => {
        assert.equal(name, "mj_observation"); count++; handler = fn;
        return new Response(JSON.stringify({offered: accepted ? ["app_mj_observation"] : []}));
      }},
      fetch: async (url, opts) => {
        assert.equal(url, "/api/mj-observation"); assert.equal(opts.cache, "no-store");
        assert.equal(opts.credentials, "same-origin"); reads++;
        return new Response(JSON.stringify({database: "read_only", shops: {state: "stale"}}));
      }
    });
    assert.equal(count, 0); assert.equal(reads, 0);
    await click(); assert.equal(count, 1); assert.equal(reads, 0);
    assert.equal(button.disabled, accepted);
    if (accepted) {
      assert.match(status.textContent, /등록했습니다/);
      assert.equal((await handler({as_of: 1, path: "/other"})).shops.state, "stale");
      assert.equal(reads, 1);
    }
  }
  console.log("PASS: page opt-in, SDK Response, exact tool name, fixed read-only URL and rejected offer");
})().catch(error => { console.error(error); process.exitCode = 1; });

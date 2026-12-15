// Offline DOM/fetch double. No browser session, network or production credentials.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');

async function test() {
  let interval, noticeWrites = 0, modelConsent;
  const nodes = new Map();
  const node = id => {
    if (!nodes.has(id)) {
      nodes.set(id, {hidden: id === 'codeDesk', value: '', focus() {}, before() {}, append() {},
        replaceChildren(...children) { this.children = children; },
        set innerHTML(_) { throw new Error('unsafe render'); },
        set textContent(value) { if (id === 'codeNotice') noticeWrites++; this.text = value; },
        get textContent() { return this.text; }});
    }
    return nodes.get(id);
  };
  const id = 'c'.repeat(32);
  let current = {id, tool: 'sum_tool', state: 'queued', seq: 1};
  let jobs = [];
  const requests = [];
  const context = {
    document: {getElementById: node, createElement: tag => {
      const elem = {append() {}};
      if (tag === 'input') modelConsent = elem;
      return elem;
    }},
    TextEncoder, crypto: require('node:crypto').webcrypto,
    setInterval(fn) { interval = fn; },
    fetch: async (path, options) => {
      assert.equal(options.headers['x-page-token'], 'local-page-token');
      assert.equal(options.headers['x-code-token'], 'local-code-token');
      const body = options.body ? JSON.parse(options.body) : null;
      requests.push({path, body});
      if (path.endsWith('/approve')) {
        assert.deepEqual(body, {approved: true, base_sha: null, candidate_sha: 'f'.repeat(64)});
        current = {...current, state: 'applying', seq: 3};
      } else if (body) {
        assert.match(body.request_id, /^[a-f0-9]{32}$/);
        assert.equal(body.tool, 'sum_tool');
        assert.equal(body.model_consent, true);
        jobs = [current];
      }
      return {ok: true, json: async () => path === '/api/code/jobs' && !body ? {jobs} : current};
    }
  };
  const script = readFileSync(join(__dirname, 'codedesk_sdk.js'), 'utf8')
    .replace('__PAGE_TOKEN__', 'local-page-token').replace('__CODE_TOKEN__', 'local-code-token');
  vm.runInNewContext(script, context);
  const drain = () => new Promise(resolve => setImmediate(resolve));
  await drain();
  node('codeBtn').onclick();
  await drain();
  node('codeTool').value = 'sum_tool';
  node('codeRequirements').value = 'test';
  await node('codeForm').onsubmit({preventDefault() {}});
  assert(!requests.some(req => req.body));
  modelConsent.checked = true;
  await node('codeForm').onsubmit({preventDefault() {}});
  await drain();
  assert.match(node('codeMessage').textContent, /접수 번호/);
  assert.equal(noticeWrites, 0);
  assert(!requests.some(req => req.path.endsWith('/approve')));
  current = {...current, state: 'review_required', seq: 2, review: {
    base_sha: null, candidate_sha: 'f'.repeat(64), permission: {wallet: ['pay']},
    warning: 'risk', verification: {ok: true}, diff: '<img src=x onerror=throw 1>'
  }};
  jobs = [current];
  await interval();
  assert.equal(node('codeReview').hidden, false);
  assert.equal(node('codeDiff').textContent, current.review.diff);
  assert.equal(noticeWrites, 1);
  await interval();
  assert.equal(noticeWrites, 1);
  await node('codeApprove').onclick();
  jobs = [{...current, state: 'applied', seq: 4}];
  current = jobs[0];
  await drain();
  await interval();
  assert.equal(node('codeReview').hidden, true);
  assert.match(node('codeNotice').textContent, /반영 완료/);
  assert.equal(noticeWrites, 2);
  await interval();
  assert.equal(noticeWrites, 2);
  // A newly connected page lists the completed state without pretending to
  // have received an offline notification.
  nodes.clear();
  vm.runInNewContext(script, context);
  await drain();
  node('codeBtn').onclick();
  await drain();
  assert.match(node('codeState').textContent, /반영 완료/);
  assert.equal(noticeWrites, 2);
}

test().then(() => console.log('Code Desk UI offline state and approval test passed')).catch(error => {
  console.error(error);
  process.exitCode = 1;
});

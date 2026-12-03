const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const brief = require('../app/brief.js');
const updates = require('../app/updates.js');

test('unprompted news counts once even when the server chat window rotates', () => {
  const tracker = updates.create();
  const news = n => ({who: 'agent', first: true, ts: n, text: '소식 ' + n});
  assert.equal(tracker.observe([news(1)], true).unread, 0); // No replay of historical alerts.
  assert.equal(tracker.observe([news(1), news(2)], true).unread, 1);
  assert.equal(tracker.observe([news(1), news(2)], true).fresh.length, 0);
  assert.equal(tracker.observe([news(2), news(3)], true).unread, 2);
  tracker.clear();
  assert.equal(tracker.observe([news(2), news(3)], true).unread, 0);
  assert.equal(tracker.observe([news(3), news(4)], false).unread, 0);
  assert.equal(tracker.observe([{who: 'agent', text: '일반 응답', ts: 5}], true).fresh.length, 0);
});

test('page tool returns saved conditions without authorizing payments', () => {
  const result = brief.normalize({budget: '30000', interests: '우유, 생수, 우유', priority: 'balanced'}, 'fixture-time');
  assert.deepEqual(result.interests, ['우유', '생수']);
  assert.equal(result.budget_credits, 30000);
  assert.equal(result.is_payment_authorization, false);
  assert.equal(result.status, 'saved');
});
test('reject invalid budgets and preferences; zero is valid', () => {
  for (const budget of ['', '-1', '1.5', '1e3', 'Infinity', '100000001', '9007199254740993']) {
    assert.throws(() => brief.normalize({budget, priority: 'balanced'}));
  }
  assert.equal(brief.normalize({budget: '0', priority: 'price'}).budget_credits, 0);
  assert.throws(() => brief.normalize({budget: '1', priority: 'pay_now'}));
  assert.throws(() => brief.normalize({budget: '1', priority: 'balanced', interests: 'a'.repeat(121)}));
});
test('restore validates saved input and never restores payment authorization', () => {
  assert.equal(brief.restore('broken').status, 'not_set');
  assert.equal(brief.restore(null).budget_credits, null);
  const saved = brief.normalize({budget: '500', priority: 'quality', interests: '침구'});
  saved.is_payment_authorization = true;
  assert.equal(brief.restore(JSON.stringify(saved)).is_payment_authorization, false);
  saved.budget_credits = -3;
  assert.equal(brief.restore(JSON.stringify(saved)).status, 'not_set');
});
test('shelf groups units into product cards and never invents a price or an expiry', () => {
  global.window = {}; global.document = {getElementById: () => null, querySelector: () => null};
  require('../app/shelf.js');
  const {groups, life} = global.window.ShopShelf;
  const unit = (id, extra) => ({id, sku: 'snack', name: '고구마스틱', grade: 'B', kind: 'food', available: true,
    supplied_at: 1000, expires_at: 11000, pricing: {opening_price: 2580}, ...extra});
  const list = groups({inventory: [unit('u1'), unit('u2', {available: false, pricing: {}}), unit('u3', {grade: 'C'}),
    {id: 'u4', sku: 'tissue', name: '휴지', grade: 'B', kind: 'goods', available: true, supplied_at: 1000, expires_at: null, pricing: {}}, null, {sku: 'no-id'}]});
  assert.deepEqual(list.map(g => [g.key, g.count, g.free, g.price]), [['snack|B', 2, 1, 2580], ['snack|C', 1, 1, 2580], ['tissue|B', 1, 1, null]]);
  assert.deepEqual(life(list[0], 6000), {share: 0.5, tone: 'ok', text: '소비기한 1시간 남음'});
  assert.equal(life(list[0], 10500).tone, 'low');
  assert.equal(life(list[0], 12000).text, '소비기한 지남');
  assert.deepEqual(life(list[2], 1000 + 7200), {share: null, text: '입고 2시간째'});   // Goods have no shelf life to draw.
  const source = fs.readFileSync(path.join(__dirname, '../app/shelf.js'), 'utf8');
  assert.ok(!source.includes('.innerHTML'), 'product names and agent text use textContent');
  assert.ok(!/fetch\(|miniapp\.chat/.test(source), 'the shelf only draws; it sends nothing on its own');
  const stage = fs.readFileSync(path.join(__dirname, '../app/stage.js'), 'utf8');
  assert.ok(!stage.includes('.innerHTML') && !/fetch\(|miniapp\.chat|XMLHttpRequest|import\(/.test(stage), 'the shop picture only draws what the shelf hands it');
  assert.ok(source.includes('window.ShopStage.feed('), 'the shelf hands each snapshot to the picture');
});
test('journal series opens at the balance before the range and closes at the observed balance', () => {
  global.window = global.window || {}; global.document = {getElementById: () => null};
  require('../app/journal.js');
  const {series, ticks} = global.window.ShopJournal;
  const noon = new Date(2026, 11, 1, 12).getTime() / 1000, yesterday = noon - 86400;
  const journal = {capital: 5000000, balance: 5003000, other_credits: 500, events: [
    {at: yesterday, kind: 'buy', name: '쌀', amount: -9000, fees: 250, balance: 4990750},
    {at: noon - 7200, kind: 'sell', name: '쌀', amount: 11500, balance: 5002250},
    {at: noon - 3600, kind: 'buy', name: '과자', amount: -2000, fees: 250, balance: 5000000},
    {at: noon - 600, kind: 'sell', name: '과자', amount: 3000, balance: 5003000}]};
  const today = series(journal, noon, 'day');
  assert.deepEqual([today.opening, today.closing, today.buys, today.sells, today.bought, today.sold, today.change], [4990750, 5003000, 1, 2, 2000, 14500, 12250]);
  const all = series(journal, noon, 'all');
  assert.deepEqual([all.opening, all.events.length, all.change], [5000000, 4, 3000]);
  assert.equal(series({...journal, events: []}, noon, 'day').opening, 5003000);   // No trades: a flat line at the balance.
  assert.deepEqual(ticks(4980000, 5010000, 3), [4980000, 4990000, 5000000, 5010000]);
});
test('page keeps required SDK and mobile install metadata', () => {
  const root = path.resolve(__dirname, '..');
  const html = fs.readFileSync(path.join(root, 'app/index.html'), 'utf8');
  for (const token of ['/miniapp.js', 'viewport-fit=cover', 'manifest.webmanifest', 'theme-color', 'apple-touch-icon']) {
    assert.ok(html.includes(token), token);
  }
  const app = fs.readFileSync(path.join(root, 'app/app.js'), 'utf8');
  assert.ok(app.includes("miniapp.offer('shopping_brief'"));
  assert.ok(!app.includes('.innerHTML'), 'untrusted chat and tool text uses textContent');
  assert.ok(app.includes('isComposing'), 'IME composition must not send a partial Korean message');
});

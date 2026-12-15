import assert from 'node:assert/strict';
import test from 'node:test';
import { SendMessage } from './send-message.ts';

const offer = {taskId: 'active-task', item: 'item', price: 100, version: '1', unit: 'item-1', expiresAt: Date.now() + 60000};
const request = {jsonrpc: '2.0', id: 1, method: 'SendMessage', params: {message: {
  messageId: crypto.randomUUID().replaceAll('-', ''), role: 'ROLE_USER', parts: [{text: '상품 문의'}],
  metadata: {from: 'test-buyer'}, taskId: offer.taskId,
}}};

for (const intent of ['inquiry', 'bargain', 'confirm']) {
  await test('metadata-only talk: ' + intent, async () => {
    const unexpected = () => assert.fail('anonymous conversation reached a payment operation');
    const result = await SendMessage(request, {taskId: offer.taskId, authenticatedBuyer: null, offer, route: 'jwt'},
      async () => ({intent, replyText: '어떤 상품을 원하시나요?', confirmedOffer: { ...offer }}),
      {issueAtomic: unexpected, verify: unexpected, revoke: unexpected});
    const status = result.result.status;
    assert.equal(status.state, 'TASK_STATE_INPUT_REQUIRED');
    assert.equal(status.message.parts[0].text, intent === 'confirm' ? '구매 권한을 확인해 주세요.' : '어떤 상품을 원하시나요?');
    if (intent === 'confirm') assert.deepEqual(result.result.artifacts[0].parts[0].data, {kind: 'no_checkout'});
    else assert.deepEqual(result.result.artifacts, []);
  });
}

await test('server-authenticated confirmation passes from decision to issuer to verification', async () => {
  const order = [];
  const principal = 'test:verified-buyer';
  const result = await SendMessage(request, {taskId: offer.taskId, authenticatedBuyer: principal, offer, route: 'jwt'},
    async () => { order.push('decide'); return {intent: 'confirm', confirmedOffer: { ...offer }}; }, {
      async issueAtomic(actualOffer, buyer, messageId, route) {
        assert.deepEqual([actualOffer, buyer, messageId, route], [offer, principal, request.params.message.messageId, 'jwt']);
        order.push('issue');
        return {checkout_jwt: 'test.payload.signature'};
      },
      async verify() { order.push('verify'); return true; },
      async revoke() { assert.fail('unexpected revocation'); },
    });
  assert.equal(result.result.status.state, 'TASK_STATE_INPUT_REQUIRED');
  assert.deepEqual(order, ['decide', 'issue', 'verify']);
});

await test('confirm must match the exact offered terms', async () => {
  const never = () => assert.fail('mismatched confirmation reached the issuer');
  for (const changed of [{ item: 'other' }, { price: 99 }, { unit: 'other' }, { version: 'old' }]) {
    const reply = await SendMessage(request, { taskId: offer.taskId, authenticatedBuyer: 'buyer', offer, route: 'jwt' },
      async () => ({ intent: 'confirm', confirmedOffer: { ...offer, ...changed } }),
      { issueAtomic: never, verify: never, revoke: never });
    assert.deepEqual(reply.result.artifacts[0].parts[0].data, {kind: 'no_checkout'});
  }
});

for (const intent of ['cancel', 'change_item']) {
  await test(intent + ' invalidates the active grant and replaces the checkout data', async () => {
    const seen = [];
    const seller = { taskId: offer.taskId, offer, route: 'jwt', authenticatedBuyer: 'buyer', actionVersion: offer.version };
    const response = await SendMessage(request, seller, async () => ({intent}), {
      async revoke(...args) { seen.push(args); return true; },
      issueAtomic: assert.fail, verify: assert.fail,
    });
    assert.deepEqual(seen, [[offer.taskId, 'buyer', offer.version]]);
    assert.deepEqual(response.result.artifacts.flatMap(a => a.parts.map(p => p.data)), [{kind: 'no_checkout'}]);
  });
}

await test('authenticated inquiry, unknown intent and delayed cancellation preserve the current checkout', async () => {
  for (const intent of ['inquiry', 'bargain', 'unknown', 'cancel', 'change_item']) {
    const result = await SendMessage(request, {taskId: offer.taskId, authenticatedBuyer: 'buyer',
      offer, actionVersion: 'previous-version', route: 'jwt'}, async () => ({intent}),
      {issueAtomic: assert.fail, revoke: assert.fail, verify: assert.fail});
    assert.deepEqual(result.result.artifacts, []);
  }
});

await test('uncertain cancellation keeps the customer checkout until revocation is confirmed', async () => {
  const seller = {taskId: offer.taskId, offer, route: 'jwt', authenticatedBuyer: 'buyer', actionVersion: offer.version};
  for (const intent of ['cancel', 'change_item']) {
    const reply = await SendMessage(request, seller, async () => ({intent}), {
      async revoke() { throw new Error('database unavailable'); }, issueAtomic: assert.fail, verify: assert.fail,
    });
    assert.deepEqual(reply.result.artifacts, []);
    assert.match(reply.result.status.message.parts[0].text, /다시 요청/);
  }
});

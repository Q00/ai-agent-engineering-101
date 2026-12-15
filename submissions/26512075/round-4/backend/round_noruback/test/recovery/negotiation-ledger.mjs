import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Pool } from 'pg';
import { PaymentLedgerService } from '../../dist/payment/ledger/payment-ledger.service.js';
import { SendMessage } from '../../../src/negotiation/send-message.ts';

const { offer, kit, buyer } = JSON.parse(readFileSync(0, 'utf8'));
const request = { id: 1, params: { message: { taskId: offer.taskId, messageId: 'confirm', parts: [] } } };
const seller = { taskId: offer.taskId, authenticatedBuyer: buyer, offer, route: 'jwt' };
const db = new Pool();
const ledger = new PaymentLedgerService(db);
const outbox = async () => (await db.query(
  'SELECT e.event_type FROM public.outbox_events o JOIN public.transaction_events e USING (event_id) ORDER BY o.created_at, o.event_id'
)).rows.map(row => row.event_type);
try {
  const decide = async () => ({ intent: 'confirm', confirmedOffer: { ...offer } });
  const reply = await SendMessage(request, seller, decide, { contextId: offer.taskId, kit });
  assert.equal(reply.result.status.state, 'TASK_STATE_INPUT_REQUIRED');
  const artifact = reply.result.artifacts[0].parts[0].data;
  assert.ok(artifact.checkout_jwt);
  // talk() retains this task and replaces last_data when a response includes data parts.
  const dataOf = response => response.result.artifacts.flatMap(a => a.parts.map(p => p.data));
  let lastData = dataOf(reply);
  assert.ok(lastData[0].checkout_jwt);
  const followup = { ...request, params: { message: { ...request.params.message, messageId: 'change' } } };
  const changed = await SendMessage(followup, { ...seller, actionVersion: offer.version }, async () => ({ intent: 'change_item' }),
    { contextId: offer.taskId, kit });
  lastData = dataOf(changed);
  assert.deepEqual(lastData, [{kind: 'no_checkout'}]);
  const replay = await SendMessage(request, seller, decide, { contextId: offer.taskId, kit });
  assert.deepEqual(dataOf(replay), lastData);
  assert.deepEqual(await outbox(), []);
  await ledger.recordPaid({ contractId: offer.taskId, contractHash: 'local-payment-fixture', wrapper: artifact, amount: BigInt(offer.price) });
  assert.deepEqual(await outbox(), []);
  await ledger.settle(offer.taskId);
  assert.deepEqual(await outbox(), ['settled']);
  await ledger.refund(offer.taskId);
  assert.deepEqual(await outbox(), ['settled', 'refunded']);
  console.log('Outbox counts: checkout=0, paid=0, settled=1, refunded=2');
} finally {
  await db.end();
}

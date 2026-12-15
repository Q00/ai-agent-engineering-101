import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { setTimeout as delay } from 'node:timers/promises';
import test from 'node:test';
import { Pool } from 'pg';
import { PaymentLedgerService } from '../../dist/payment/ledger/payment-ledger.service.js';
import { PaymentEventConsumer } from '../../dist/payment/consumers/payment-event.consumer.js';
import { OutboxService } from '../../dist/outbox/outbox.service.js';
import { OutboxPublisher } from '../../dist/outbox/outbox-publisher.js';

const accounts = ['user', 'seller', 'platform'];
const phases = ['settlement', 'refund'];
const states = ['paid', 'settled', 'refunded'];
const deltas = [-1000n, 970n, 30n];

async function checkStage(pool, id, stage) {
  const snapshot = await new PaymentLedgerService(pool).readTransaction(id);
  assert.equal(snapshot.status, states[stage]);
  const entries = phases.slice(0, stage).flatMap((phase, index) =>
    accounts.map((account, i) => ({ phase, account, delta: index ? -deltas[i] : deltas[i] })));
  assert.deepEqual(snapshot.entries, entries);
  assert.deepEqual(snapshot.events.map(e => e.eventType), states.slice(1, stage + 1));
  const ids = snapshot.events.map(e => e.eventId);
  const outbox = await pool.query(
    'SELECT event_id FROM public.outbox_events JOIN public.transaction_events USING (event_id) WHERE txn_id = $1',
    [id]);
  assert.deepEqual(outbox.rows.map(r => r.event_id).sort((a, b) => a.localeCompare(b)), [...ids].sort((a, b) => a.localeCompare(b)));
  if (stage === 2) assert.equal(snapshot.events[1].payload.reverses_event_id, ids[0]);
  return ids;
}

// All writes use the real database. Only the final COMMIT is intercepted.
function failBeforeCommit(pool) {
  return new PaymentLedgerService({
    async connect() {
      const client = await pool.connect();
      return {
        async query(sql, ...args) {
          if (sql === 'COMMIT') throw new Error('injected before COMMIT');
          return client.query(sql, ...args);
        },
        release: discard => client.release(discard),
      };
    },
  });
}

async function simultaneous(pool, observer, id, method) {
  const ledger = new PaymentLedgerService(pool);
  const gate = await observer.connect();
  let results;
  try {
    await gate.query('BEGIN');
    await gate.query('SELECT txn_id FROM public.payment_trades WHERE txn_id = $1 FOR UPDATE', [id]);
    results = Promise.allSettled(Array.from({ length: 20 }, () => ledger[method](id)));
    // Hold the target row until all 20 DB sessions are actually waiting on locks.
    const deadline = Date.now() + 15000;
    for (;;) {
      const { rows } = await observer.query(
        "SELECT count(*)::int AS n FROM pg_stat_activity WHERE application_name = $1 AND wait_event_type = 'Lock'",
        [pool.options.application_name]);
      if (rows[0].n === 20) break;
      assert.ok(Date.now() < deadline, 'did not observe 20 concurrent DB lock waiters');
      await delay(20);
    }
  } finally {
    try { await gate.query('ROLLBACK'); } finally { gate.release(); }
  }
  return (await results).map(result => {
    if (result.status === 'rejected') throw result.reason;
    return result.value.eventId;
  });
}

function kafka(command, args) {
  return execFileSync('docker', ['exec', process.env.RECOVERY_KAFKA_CONTAINER,
    '/opt/kafka/bin/' + command + '.sh', '--bootstrap-server', 'localhost:9092',
    '--topic', 'payment-recovery', ...args], { encoding: 'utf8', timeout: 45000 });
}

await test('payment recovery on PostgreSQL and Kafka', async t => {
  assert.ok(process.env.RECOVERY_KAFKA_CONTAINER, 'Run npm run test:recovery');
  const id = randomUUID();
  const pool = new Pool({ application_name: id, max: 20 });
  const observer = new Pool();
  try {
    await new PaymentLedgerService(pool).recordPaid({
      contractId: id, contractHash: 'test-contract', wrapper: { id }, amount: 1000n,
    });
    let ids;
    for (const [index, method] of ['settle', 'refund'].entries()) {
      await t.test(method + ' rolls back before COMMIT', async () => {
        await assert.rejects(failBeforeCommit(pool)[method](id), /injected before COMMIT/);
        await checkStage(observer, id, index);
      });
      await t.test(method + ' with 20 simultaneous requests', async () => {
        const returned = await simultaneous(pool, observer, id, method);
        ids = await checkStage(observer, id, index + 1);
        assert.deepEqual(returned, Array(20).fill(ids[index]));
        t.diagnostic(method + ': 20/20 returned event_id ' + ids[index]);
      });
    }

    for (const [index, eventId] of ids.entries()) {
      await t.test(states[index + 1] + ' publisher restarts after Kafka ACK', async () => {
        for (const mode of ['crash-after-ack', 'restart']) {
          const child = spawnSync(process.execPath, ['test/recovery/publish-once.mjs', mode],
            { encoding: 'utf8', timeout: 55000 });
          if (child.error) throw child.error;
          if (mode === 'crash-after-ack') assert.equal(child.signal, 'SIGKILL', child.stderr);
          else assert.equal(child.status, 0, child.stderr);
          const { rows } = await observer.query(
            `SELECT published_at IS NOT NULL AS published, attempts,
                    extract(epoch FROM (next_attempt_at - clock_timestamp())) * 1000 AS wait_ms
             FROM public.outbox_events WHERE event_id = $1`,
            [eventId]);
          assert.equal(rows[0].published, mode === 'restart');
          const history = await observer.query(
            'SELECT attempt_no, stage FROM public.payment_outbox_attempts WHERE event_id = $1 ORDER BY attempt_no, recorded_at, stage DESC',
            [eventId]);
          const stages = [{ attempt_no: 1, stage: 'started' }];
          if (mode === 'restart') stages.push({ attempt_no: 2, stage: 'started' }, { attempt_no: 2, stage: 'published' });
          assert.deepEqual(history.rows, stages);
          assert.equal(rows[0].attempts, mode === 'restart' ? 2 : 1);
          const offset = kafka('kafka-get-offsets', ['--time', 'latest']).trim();
          assert.equal(offset, 'payment-recovery:0:' + (2 * index + (mode === 'restart' ? 2 : 1)));
          if (mode === 'crash-after-ack') await delay(Math.max(0, Math.ceil(Number(rows[0].wait_ms))));
        }
      });
    }

    await t.test('four Kafka deliveries apply two consumer updates', async () => {
      const raw = kafka('kafka-console-consumer', ['--partition', '0', '--offset', 'earliest',
        '--max-messages', '4', '--timeout-ms', '15000']);
      const deliveries = raw.trim().split('\n').map(line => JSON.parse(line));
      assert.deepEqual(deliveries.map(m => m.eventId), [ids[0], ids[0], ids[1], ids[1]]);
      const consumer = new PaymentEventConsumer(observer);
      const outcomes = [];
      for (const message of deliveries) outcomes.push(await consumer.consume(id, message));
      assert.deepEqual(outcomes, ['applied', 'duplicate', 'applied', 'duplicate']);
      const processed = await observer.query('SELECT event_id FROM public.processed_events WHERE consumer_name = $1', [id]);
      assert.deepEqual(processed.rows.map(r => r.event_id).sort((a, b) => a.localeCompare(b)), [...ids].sort((a, b) => a.localeCompare(b)));
      const totals = await observer.query(
        'SELECT settled_count, settled_amount, settled_fee, refunded_count, refunded_amount, refunded_fee ' +
        'FROM public.payment_event_aggregates WHERE consumer_name = $1', [id]);
      assert.deepEqual(totals.rows, [{
        settled_count: '1', settled_amount: '1000', settled_fee: '30',
        refunded_count: '1', refunded_amount: '1000', refunded_fee: '30',
      }]);
      await checkStage(observer, id, 2);
      t.diagnostic('Kafka event IDs: ' + deliveries.map(m => m.eventId).join(', '));
      t.diagnostic('Consumer: ' + outcomes.join(', ') + ' ' + JSON.stringify(totals.rows[0]));
    });

    await t.test('a stalled ACK and a rejected retry defer only A and its refund', { timeout: 30000 }, async () => {
      const ledger = new PaymentLedgerService(pool);
      const first = randomUUID();
      const second = randomUUID();
      for (const txn of [first, second]) {
        await ledger.recordPaid({ contractId: txn, contractHash: txn, wrapper: { txn }, amount: 1000n });
        await ledger.settle(txn);
        if (txn === first) await ledger.refund(txn);
      }
      const [settled, refunded] = (await ledger.readTransaction(first)).events;
      const [independent] = (await ledger.readTransaction(second)).events;
      const sent = [];
      const outbox = new OutboxService(observer);
      let lateAck;
      let fail = true;
      const publisher = new OutboxPublisher(pool, { async publish(message) {
        sent.push(message.eventId);
        if (message.eventId === settled.eventId && fail) {
          if (!lateAck) return new Promise(resolve => { lateAck = resolve; });
          throw new Error('injected failure');
        }
      } });
      await assert.rejects(publisher.publishNext(), /acknowledgement timed out/);
      assert.equal(await publisher.publishNext(), true);
      lateAck();
      assert.equal((await outbox.findOne(settled.eventId)).published_at, null);
      assert.equal((await outbox.findOne(independent.eventId)).next_attempt_at, null);
      assert.equal(await publisher.publishNext(), false);
      assert.deepEqual(sent, [settled.eventId, independent.eventId]);
      for (const seconds of [5, 10]) {
        const { rows } = await observer.query(
          `SELECT extract(epoch FROM (o.next_attempt_at - a.recorded_at)) AS backoff, a.error_code
           FROM public.outbox_events o JOIN public.payment_outbox_attempts a
             ON o.event_id = a.event_id AND o.attempts = a.attempt_no
           WHERE o.event_id = $1 AND a.stage = 'delivery_failed' AND o.published_at IS NULL`, [settled.eventId]);
        const expectedCode = seconds === 5 ? 'broker_publish_timeout' : 'broker_publish_failed';
        assert.equal(rows[0].error_code, expectedCode);
        const entry = await outbox.findOne(settled.eventId);
        assert.equal(entry.error_code, expectedCode);
        assert.ok(entry.next_attempt_at instanceof Date);
        assert.equal((await outbox.findOne(refunded.eventId)).attempts, 0);
        assert.equal(await publisher.publishNext(), false);
        assert.ok(Math.abs(Number(rows[0].backoff) - seconds) < 1);
        // Advance this fixture's deadline to exercise the next attempt without sleeping.
        await observer.query('UPDATE public.outbox_events SET next_attempt_at = now() WHERE event_id = $1', [settled.eventId]);
        if (seconds === 5) await assert.rejects(publisher.publishNext(), /injected failure/);
      }
      fail = false;
      assert.equal(await publisher.publishNext(), true);
      assert.equal(await publisher.publishNext(), true);
      assert.deepEqual(sent, [settled.eventId, independent.eventId, settled.eventId, settled.eventId, refunded.eventId]);
      assert.equal(await publisher.publishNext(), false);
    });
  } finally {
    await Promise.all([pool.end(), observer.end()]);
  }
});

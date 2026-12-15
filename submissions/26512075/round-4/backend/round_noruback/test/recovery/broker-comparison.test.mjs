import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import test from 'node:test';
import { setTimeout as delay } from 'node:timers/promises';
import { ConfigService } from '@nestjs/config';
import { Kafka } from 'kafkajs';
import { Pool } from 'pg';
import { OutboxService } from '../../dist/outbox/outbox.service.js';
import { PaymentEventConsumer } from '../../dist/payment/consumers/payment-event.consumer.js';
import { PaymentLedgerService } from '../../dist/payment/ledger/payment-ledger.service.js';
import { PaymentKafkaWorker } from '../../dist/payment/payment-kafka.worker.js';

const faultDelayMs = 750;

// The local FIFO acknowledges enqueue. Consumption runs separately, in delivery order.
function startLocal(outbox, events, group) {
  const stop = new AbortController();
  let draining = Promise.resolve();
  let failure;
  const publishing = outbox.publishUntilStopped({
    async publish(message) {
      draining = draining.then(() => events.consume(group, message)).catch(error => { failure = error; });
    },
  }, stop.signal);
  return async () => {
    stop.abort();
    await publishing;
    await draining;
    if (failure) throw failure;
  };
}

async function startKafka(outbox, events, group) {
  const topic = 'test-payment-' + randomUUID();
  const brokers = process.env.KAFKA_BROKERS;
  const admin = new Kafka({ brokers: brokers.split(',').map(b => b.trim()) }).admin();
  const worker = new PaymentKafkaWorker(new ConfigService({
    KAFKA_BROKERS: brokers, PAYMENT_KAFKA_GROUP: group, PAYMENT_KAFKA_TOPIC: topic,
  }), outbox, events);
  await admin.connect();
  let created = false;
  async function close() {
    try {
      await worker.beforeApplicationShutdown();
      if (created) {
        try {
          const { groups } = await admin.listGroups();
          if (groups.some(g => g.groupId === group)) await admin.deleteGroups([group]);
        } finally {
          await admin.deleteTopics({ topics: [topic] });
        }
      }
    } finally {
      await admin.disconnect();
    }
  }
  try {
    created = await admin.createTopics({ topics: [{ topic, numPartitions: 3, replicationFactor: 1 }] });
    assert.ok(created);
    worker.onApplicationBootstrap();
    return close;
  } catch (error) {
    await close();
    throw error;
  }
}

async function experiment(t, db, trial, transport, start) {
  const group = 'test-recovery-' + randomUUID();
  const ledger = new PaymentLedgerService(db);
  const ids = [];
  for (const label of ['A', 'B']) {
    const id = randomUUID();
    await ledger.recordPaid({ contractId: id, contractHash: id, wrapper: { id }, amount: 1000n });
    ids.push((await ledger.settle(id)).eventId);
    if (label === 'A') ids.push((await ledger.refund(id)).eventId);
  }
  const [settled, refunded, independent] = ids;
  const labels = new Map([[settled, 'A.settled'], [refunded, 'A.refunded'], [independent, 'B.settled']]);
  let faultStart;
  let faultEnd;
  // Both transports receive the same pre-send fault through the real publisher.
  class ExperimentOutbox extends OutboxService {
    publishNext(broker) {
      return super.publishNext({
        async publish(message) {
          if (message.eventId === settled && faultStart === undefined) {
            faultStart = performance.now();
            await delay(faultDelayMs);
            faultEnd = performance.now();
            throw new Error('injected first settlement send failure');
          }
          await broker.publish(message);
        },
      });
    }
  }
  const committed = [];
  const consumer = new PaymentEventConsumer(db);
  const close = await start(new ExperimentOutbox(db), {
    async consume(name, message) {
      const outcome = await consumer.consume(name, message);
      if (outcome === 'applied') committed.push({ id: message.eventId, at: performance.now() });
      return outcome;
    },
  }, group);
  try {
    const deadline = performance.now() + 30000;
    while (committed.length < 3) {
      assert.ok(performance.now() < deadline, transport + ' timed out waiting for aggregate commits');
      await delay(25);
    }
    const applied = committed.map(c => c.id);
    assert.ok(applied.includes(independent));
    assert.deepEqual(applied.filter(id => id !== independent), [settled, refunded]);
    const totals = await db.query(
      'SELECT settled_count, refunded_count FROM public.payment_event_aggregates WHERE consumer_name=$1', [group]);
    assert.deepEqual(totals.rows, [{ settled_count: '2', refunded_count: '1' }]);
  } finally {
    await close();
  }

  const { rows: attempts } = await db.query(
    `SELECT event_id, attempt_no, stage, error_code, recorded_at FROM public.payment_outbox_attempts
     WHERE event_id = ANY($1::uuid[]) ORDER BY recorded_at, attempt_no, stage DESC`, [ids]);
  assert.deepEqual(attempts.map(r => [labels.get(r.event_id), r.attempt_no, r.stage, r.error_code]), [
    ['A.settled', 1, 'started', null],
    ['A.settled', 1, 'delivery_failed', 'broker_publish_failed'],
    ['B.settled', 1, 'started', null],
    ['B.settled', 1, 'published', null],
    ['A.settled', 2, 'started', null],
    ['A.settled', 2, 'published', null],
    ['A.refunded', 1, 'started', null],
    ['A.refunded', 1, 'published', null],
  ]);
  t.diagnostic(JSON.stringify({ trial, transport, attempts: attempts.map(r => ({ ...r, event: labels.get(r.event_id) })) }));
  const metrics = {
    trial, transport,
    retries: attempts.filter(r => r.stage === 'started' && r.attempt_no > 1).length,
    retry_wait_ms: attempts[4].recorded_at - attempts[1].recorded_at,
    failure_to_settled_commit_ms: Math.round(committed.find(c => c.id === settled).at - faultEnd),
    fault_to_refunded_commit_ms: Math.round(committed.find(c => c.id === refunded).at - faultStart),
    commit_order: committed.map(c => labels.get(c.id)),
  };
  t.diagnostic(JSON.stringify(metrics));
  return metrics;
}

await test('compare recovery from a delayed first settlement send', async t => {
  const db = new Pool();
  try {
    const results = { 'local-fifo': [], kafka: [] };
    const transports = [['local-fifo', startLocal], ['kafka', startKafka]];
    for (let trial = 1; trial <= 3; trial++) {
      for (const [name, start] of transports) {
        results[name].push(await experiment(t, db, trial, name, start));
      }
      transports.reverse();
    }
    const medians = Object.fromEntries(Object.entries(results).map(([name, runs]) => [
      name, runs.map(run => run.fault_to_refunded_commit_ms).sort((a, b) => a - b)[1],
    ]));
    t.diagnostic(JSON.stringify({
      trials_per_transport: 3, median_fault_to_refunded_commit_ms: medians,
      kafka_minus_local_median_ms: medians.kafka - medians['local-fifo'],
    }));
  } finally {
    await db.end();
  }
});

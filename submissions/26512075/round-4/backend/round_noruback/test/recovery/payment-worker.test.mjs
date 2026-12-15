import assert from 'node:assert/strict';
import { randomBytes, randomUUID } from 'node:crypto';
import net from 'node:net';
import test from 'node:test';
import { setImmediate as flush, setTimeout as delay } from 'node:timers/promises';
import { NestFactory } from '@nestjs/core';
import { Kafka } from 'kafkajs';
import { Pool } from 'pg';
import { signSyntheticContract } from '../../dist/contracts/synthetic-contract.fixture.js';
import { PaymentKafkaWorker } from '../../dist/payment/payment-kafka.worker.js';
import { PaymentWorkflowService } from '../../dist/payment/payment-workflow.service.js';

async function waitFor(description, predicate, timeout = 30000) {
  const deadline = Date.now() + timeout;
  while (!(await predicate())) {
    assert.ok(Date.now() < deadline, description);
    await delay(100);
  }
}

await test('disabled Kafka does not create clients', async t => {
  const create = t.mock.method(Kafka.prototype, 'producer');
  const worker = new PaymentKafkaWorker({ get: () => '  ,  ' });
  worker.onApplicationBootstrap();
  assert.equal(worker.snapshot().status, 'disabled');
  await worker.beforeApplicationShutdown();
  assert.equal(create.mock.callCount(), 0);
});

await test('one retry loop backs off to 30 seconds and cancels on shutdown', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let producers = 0;
  let consumers = 0;
  const client = disconnect => ({ events: {}, on() {}, disconnect });
  const create = t.mock.method(Kafka.prototype, 'producer', () => {
    producers++;
    return {
      ...client(async () => { producers--; }),
      async connect() { throw new Error('offline'); },
    };
  });
  t.mock.method(Kafka.prototype, 'consumer', () => {
    consumers++;
    return client(async () => { consumers--; });
  });
  const worker = new PaymentKafkaWorker({ get: name => name === 'KAFKA_BROKERS' ? 'offline:9092' : undefined });
  assert.equal(worker.onApplicationBootstrap(), undefined);
  worker.onApplicationBootstrap();
  for (const [attempt, ms] of [1000, 2000, 4000, 8000, 16000, 30000, 30000].entries()) {
    await flush();
    assert.deepEqual(worker.snapshot(), { status: 'reconnecting', retryDelayMs: ms });
    assert.deepEqual([producers, consumers], [0, 0]);
    t.mock.timers.tick(ms - 1);
    await flush();
    assert.equal(create.mock.callCount(), attempt + 1);
    if (attempt < 6) t.mock.timers.tick(1);
  }
  await worker.beforeApplicationShutdown();
  worker.onApplicationBootstrap();
  t.mock.timers.tick(60000);
  await flush();
  assert.equal(create.mock.callCount(), 7);
  assert.equal(worker.snapshot().status, 'stopped');
});

// Only the KafkaJS worker in this test process loses connectivity. The admin client
// opens its own sockets so it can inspect offsets throughout the outage.
function brokerGate(t, brokers) {
  const ports = new Set(brokers.map(b => Number(b.split(':').at(-1))));
  const connect = net.connect;
  const sockets = new Set();
  let online = false;
  t.mock.method(net, 'connect', (options, ...args) => {
    if (!ports.has(Number(options.port))) return connect(options, ...args);
    if (!online) return new net.Socket().destroy(new Error('test broker offline'));
    const socket = connect(options, ...args);
    sockets.add(socket);
    socket.once('close', () => sockets.delete(socket));
    return socket;
  });
  return {
    recover() { online = true; },
    interrupt() {
      assert.ok(sockets.size > 0, 'worker has no broker connections');
      online = false;
      for (const socket of sockets) socket.destroy(new Error('test broker disconnected'));
    },
  };
}

await test('Nest worker publishes checkout and commits the group offset only after aggregation', async t => {
  const id = randomUUID();
  const topic = 'test-payment-' + id;
  const groupId = 'test-aggregates-' + id;
  const keys = { buyer: randomBytes(32).toString('hex'), seller: randomBytes(32).toString('hex') };
  process.env.PAYMENT_SIMULATION_KEYS = JSON.stringify(keys);
  process.env.PAYMENT_KAFKA_TOPIC = topic;
  process.env.PAYMENT_KAFKA_GROUP = groupId;
  const brokers = process.env.KAFKA_BROKERS.split(',').map(b => b.trim());
  const admin = new Kafka({
    brokers,
    socketFactory: ({ host, port, onConnect }) => new net.Socket().connect({ host, port }, onConnect),
  }).admin();
  await admin.connect();
  const db = new Pool({ connectionString: process.env.PAYMENT_DATABASE_URL });
  let app;
  let created = false;
  async function groupOffset() {
    const [result] = await admin.fetchOffsets({ groupId, topics: [topic] });
    return result.partitions[0].offset;
  }
  try {
    created = await admin.createTopics({ topics: [{ topic, numPartitions: 1, replicationFactor: 1 }] });
    assert.ok(created);
    const { AppModule } = await import('../../dist/app.module.js');
    app = await NestFactory.create(AppModule, { abortOnError: false, logger: ['warn', 'error'] });
    const workflow = app.get(PaymentWorkflowService);
    const agreement = {
      agreementId: id, contractId: id, buyer: 'buyer', seller: 'seller', amount: 1000,
      currency: 'credits', agreedAt: new Date().toISOString(),
    };
    const heldId = randomUUID();
    const held = { ...agreement, agreementId: heldId, contractId: heldId };
    await workflow.checkout({
      agreement: held, wrapper: signSyntheticContract(held, keys),
      mandate: { auto_limit: 1000, trusted: ['seller'], blocked: [] },
    });
    await db.query(`INSERT INTO public.payment_outbox_holds(event_id)
      SELECT event_id FROM public.transaction_events WHERE txn_id=$1 AND event_type='settled'`, [heldId]);
    await workflow.refund(heldId);
    const network = brokerGate(t, brokers);
    await app.listen(0, '127.0.0.1');
    const worker = app.get(PaymentKafkaWorker);
    const base = await app.getUrl();
    async function checkHealth(online) {
      for (const path of ['/database', '/payment']) {
        const response = await fetch(base + path);
        assert.equal(response.status, 200);
        assert.equal((await response.json()).status, 'ready');
      }
      const response = await fetch(base + '/kafka');
      assert.equal(response.status, online ? 200 : 503);
      const { status } = await response.json();
      if (online) assert.equal(status, 'ready');
      else assert.ok(['connecting', 'reconnecting'].includes(status));
    }
    async function outbox(txnId) {
      const { rows } = await db.query(`SELECT event_id, attempts, published_at FROM public.outbox_events
        JOIN public.transaction_events USING(event_id) WHERE txn_id=$1 AND event_type='settled'`, [txnId]);
      assert.equal(rows.length, 1);
      return rows[0];
    }
    await waitFor('initial connection did not fail', () => worker.snapshot().status === 'reconnecting');
    await checkHealth(false);
    const checkout = await workflow.checkout({
      agreement, wrapper: signSyntheticContract(agreement, keys),
      mandate: { auto_limit: 1000, trusted: ['seller'], blocked: [] },
    });
    assert.equal(checkout.status, 'settled');
    const pending = await outbox(id);
    assert.equal(pending.published_at, null);
    assert.equal(pending.attempts, 0);
    t.diagnostic('Offline startup: both DBs ready, Kafka unavailable, settlement retained');

    const gate = await db.connect();
    try {
      await gate.query('BEGIN');
      await gate.query('LOCK TABLE public.payment_event_aggregates IN SHARE MODE');
      const before = await groupOffset();
      network.recover();
      await waitFor('consumer did not reach aggregate write', async () => {
        const { rowCount } = await db.query(`SELECT 1 FROM pg_locks
          WHERE relation = 'public.payment_event_aggregates'::regclass AND NOT granted`);
        return rowCount > 0;
      });
      assert.equal((await db.query('SELECT * FROM public.processed_events WHERE consumer_name=$1', [groupId])).rowCount, 0);
      assert.equal(await groupOffset(), before);
      t.diagnostic('Aggregate INSERT blocked: no processed event visible; Kafka group offset ' + before);
    } finally {
      try { await gate.query('ROLLBACK'); } finally { gate.release(); }
    }

    await waitFor('settlement offset not committed', async () => (await groupOffset()) === '1');
    await checkHealth(true);
    assert.equal((await outbox(id)).event_id, pending.event_id);
    const totals = async () => (await db.query(
      'SELECT settled_count, refunded_count FROM public.payment_event_aggregates WHERE consumer_name=$1', [groupId],
    )).rows;
    assert.deepEqual(await totals(), [{ settled_count: '1', refunded_count: '0' }]);
    // Sequence increments survive rollbacks, so we can observe a real failed refund INSERT/UPDATE.
    await db.query("CREATE SEQUENCE worker_refund_failures");
    await db.query(`ALTER TABLE public.payment_event_aggregates ADD CONSTRAINT test_refund_failure
      CHECK (refunded_count = 0 OR nextval('worker_refund_failures') < 0)`);
    await workflow.refund(id);
    await waitFor('no rolled-back refund attempt observed', async () =>
      (await db.query('SELECT is_called FROM worker_refund_failures')).rows[0].is_called);
    assert.equal(await groupOffset(), '1');
    assert.deepEqual(await totals(), [{ settled_count: '1', refunded_count: '0' }]);
    assert.equal((await db.query('SELECT event_id FROM public.processed_events WHERE consumer_name=$1', [groupId])).rowCount, 1);
    t.diagnostic('Refund transaction rolled back: group offset remains 1');
    await db.query('ALTER TABLE public.payment_event_aggregates DROP CONSTRAINT test_refund_failure');
    await waitFor('refund offset not committed', async () => (await groupOffset()) === '2');
    assert.deepEqual(await totals(), [{ settled_count: '1', refunded_count: '1' }]);
    const { rows } = await db.query(`SELECT e.event_type, o.published_at IS NOT NULL AS published
      FROM public.transaction_events e JOIN public.outbox_events o USING (event_id)
      JOIN public.processed_events p USING (event_id) WHERE e.txn_id=$1 AND p.consumer_name=$2
      ORDER BY e.event_type`, [id, groupId]);
    assert.deepEqual(rows, [{ event_type: 'refunded', published: true }, { event_type: 'settled', published: true }]);
    const preserved = await db.query(`SELECT attempts, published_at FROM public.outbox_events
      JOIN public.transaction_events USING(event_id) WHERE txn_id=$1`, [heldId]);
    assert.deepEqual(preserved.rows, Array(2).fill({ attempts: 0, published_at: null }));
    t.diagnostic('DB committed: settled_count=1 at offset 1; refunded_count=1 at offset 2');

    network.interrupt();
    const nextId = randomUUID();
    const next = { ...agreement, agreementId: nextId, contractId: nextId };
    const offline = await workflow.checkout({
      agreement: next, wrapper: signSyntheticContract(next, keys),
      mandate: { auto_limit: 1000, trusted: ['seller'], blocked: [] },
    });
    assert.equal(offline.status, 'settled');
    await waitFor('runtime disconnect not detected', () => worker.snapshot().status === 'reconnecting');
    await checkHealth(false);
    const queued = await outbox(nextId);
    assert.equal(queued.published_at, null);
    assert.equal(await groupOffset(), '2');
    network.recover();
    // The lost group member can remain registered until Kafka's session timeout.
    await waitFor('queued settlement was not recovered', async () => (await groupOffset()) === '3', 65000);
    await checkHealth(true);
    const sent = await outbox(nextId);
    assert.equal(sent.event_id, queued.event_id);
    assert.ok(sent.published_at);
    assert.deepEqual(await totals(), [{ settled_count: '2', refunded_count: '1' }]);
    const { groups } = await admin.describeGroups([groupId]);
    assert.equal(groups[0].members.length, 1);
    await app.close();
    app = undefined;
    assert.equal(worker.snapshot().status, 'stopped');
    assert.equal((await admin.describeGroups([groupId])).groups[0].members.length, 0);
    t.diagnostic('Runtime disconnect: same event recovered once, group member left on shutdown');
  } finally {
    try {
      await app?.close();
      if (created) {
        if ((await admin.listGroups()).groups.some(g => g.groupId === groupId)) await admin.deleteGroups([groupId]);
        await admin.deleteTopics({ topics: [topic] });
      }
    } finally {
      await Promise.all([db.end(), admin.disconnect()]);
    }
  }
});

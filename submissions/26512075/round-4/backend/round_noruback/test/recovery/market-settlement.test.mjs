import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { connect, createServer } from 'node:net';
import { test } from 'node:test';
import { setTimeout as sleep } from 'node:timers/promises';
import { promisify } from 'node:util';
import { NestFactory } from '@nestjs/core';
import { Kafka, Partitioners } from 'kafkajs';
import { Pool } from 'pg';
import { deliver, SettlementPending } from '../../dist/payment/payment-delivery.js';
import { PaymentEventConsumer } from '../../dist/payment/consumers/payment-event.consumer.js';
import { PaymentLedgerService } from '../../dist/payment/ledger/payment-ledger.service.js';
import { OutboxService } from '../../dist/outbox/outbox.service.js';

await test('consumer retries, failed quarantine and stale batch', async () => {
  const record = {
    group: 'test',
    topic: 'test',
    partition: 0,
    offset: '9007199254740999',
    value: Buffer.from('{}'),
  };
  const calls = [];
  const h = {
    consume: async () => {
      calls.push('attempt');
      throw new SettlementPending();
    },
    active: () => true,
    heartbeat: async () => {},
    sleep: async () => {},
    quarantine: async (_, reason, attempts) => calls.push([reason, attempts]),
    commit: async (next) => calls.push(next),
  };
  await deliver(record, h);
  assert.deepEqual(calls, [...Array(5).fill('attempt'), ['settlement_pending', 5], '9007199254741000']);
  calls.length = 0;
  await assert.rejects(
    deliver(
      { ...record, value: null },
      {
        ...h,
        quarantine: async () => {
          throw Error('database offline');
        },
      },
    ),
    /database offline/,
  );
  await assert.rejects(
    deliver(record, {
      ...h,
      consume: async () => {
        throw Error('pool down');
      },
    }),
    /pool down/,
  );
  assert.equal(await deliver(record, { ...h, active: () => false }), false);
  assert.deepEqual(calls, []);
  let stale = false;
  assert.equal(
    await deliver(record, {
      ...h,
      active: () => !stale,
      consume: async () => {
        stale = true;
      },
    }),
    false,
  );
  assert.deepEqual(calls, []);
});

async function eventually(check, label) {
  const deadline = Date.now() + 45000;
  while (Date.now() < deadline) {
    if (await check()) return;
    await sleep(150);
  }
  assert.fail(label);
}

await test('market → inventory DB → Nest → ledger / outbox → kafka → aggregate', async (t) => {
  const env = process.env;
  const originalEnv = { ...env };
  t.after(() => {
    for (const name of Object.keys(env)) if (!(name in originalEnv)) delete env[name];
    Object.assign(env, originalEnv);
  });
  assert.equal(env.R4_DISPOSABLE_TEST, '1', 'use npm run test:settlement');
  assert.equal(env.DB_HOST, '127.0.0.1');
  assert.equal(env.DB_DATABASE, 'round4');
  const payment = new URL(env.PAYMENT_DATABASE_URL);
  assert.equal(payment.hostname, env.DB_HOST);
  assert.equal(payment.port, env.DB_PORT);
  assert.equal(env.PGPORT, env.DB_PORT);
  assert.equal(payment.pathname, '/payment_lab');
  const brokers = env.KAFKA_BROKERS.split(',');
  assert.ok(
    brokers.every((b) => /^(127\.0\.0\.1|localhost):\d+$/.test(b)),
    'local test broker required',
  );
  const topic = 'market-test-' + randomUUID();
  const groupId = topic + '-group';
  // Keep the seed endpoint offline until the HTTP requests have committed.
  // Only this test's bootstrap connections go through the gate.
  let online = false;
  let refused = 0;
  const [host, port] = brokers[0].split(':');
  const gate = createServer((client) => {
    if (!online) {
      refused++;
      client.destroy();
      return;
    }
    const upstream = connect(Number(port), host);
    client.on('error', () => upstream.destroy());
    upstream.on('error', () => client.destroy());
    client.on('close', () => upstream.destroy());
    upstream.on('close', () => client.destroy());
    client.pipe(upstream).pipe(client);
  });
  await new Promise((resolve, reject) => gate.once('error', reject).listen(0, '127.0.0.1', resolve));
  t.after(() => gate.close());
  Object.assign(env, {
    PAYMENT_KAFKA_GROUP: groupId,
    PAYMENT_KAFKA_TOPIC: topic,
    KAFKA_BROKERS: '127.0.0.1:' + gate.address().port,
    OBSERVE_APP_KEY: '',
    OBSERVE_APP_SECRET: '',
  });
  const { AppModule } = await import('../../dist/app.module.js');
  const db = new Pool({ connectionString: payment.href });
  const query = async (sql, args) => (await db.query(sql, args)).rows;
  const kafka = new Kafka({ brokers, clientId: topic });
  const admin = kafka.admin();
  const producer = kafka.producer({ createPartitioner: Partitioners.DefaultPartitioner });
  let app;
  let created;
  try {
    assert.deepEqual(await query('SELECT count(*)::int AS n FROM transaction_events'), [{ n: 0 }]);
    app = await NestFactory.create(AppModule, { abortOnError: false, logger: false });
    await app.listen(0, '127.0.0.1');
    const url = (await app.getUrl()) + '/payment/market-settlements';
    const childEnv = { ...env, R4_NEST_SETTLEMENT_URL: url };
    for (const key of Object.keys(childEnv)) if (/^(all|https?|no)_proxy$/i.test(key)) delete childEnv[key];
    const { stderr } = await promisify(execFile)(
      env.R4_PYTHON || 'python3',
      ['-B', 'test/recovery/market-settlement.test.py', '-v'],
      { env: childEnv, timeout: 45000 },
    );
    t.diagnostic(stderr.trim());
    assert.ok(refused > 0, 'worker must attempt to connect while API stays available');
    const [event] = await query(
      `SELECT event_id AS "eventId",payload,auth_tag AS "authTag" FROM transaction_events WHERE payload->'market_settlement'->>'order_id'='order-acp'`,
    );
    assert.ok(event?.eventId);
    const order = event.payload.market_settlement;
    const history = await (await fetch(url)).json();
    assert.deepEqual(
      history.map((row) => [row.order_id, row.delivery_state]),
      [
        ['order-conflict', 'conflict'],
        ['order-direct', 'delivered'],
        ['order-acp', 'delivered'],
      ],
    );
    const send = (body) =>
      fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    await Promise.all(
      Array.from({ length: 10 }, async () => {
        const res = await send(order);
        assert.equal(res.status, 200);
        assert.equal((await res.json()).event_id, event.eventId);
      }),
    );
    for (const change of [{ amount: order.amount + 1 }, { checkout_hash: 'different' }, { shop_fee: 0 }]) {
      assert.equal((await send({ ...order, ...change })).status, 409);
    }
    for (const table of [
      'payment_market_orders',
      'payment_trades',
      'payment_trade_items',
      'transaction_events',
      'outbox_events',
    ]) {
      assert.equal((await query(`SELECT count(*)::int AS n FROM ${table}`))[0].n, 2, table);
    }
    assert.deepEqual(
      await query(`SELECT count(*)::int AS n,sum(delta)::int AS total FROM ledger_entries GROUP BY txn_id`),
      [
        { n: 3, total: 0 },
        { n: 3, total: 0 },
      ],
    );

    const outbox = app.get(OutboxService);
    await assert.rejects(
      outbox.publishNext({
        publish: async () => {
          throw Error('broker offline');
        },
      }),
      /broker offline/,
    );
    assert.equal(
      (await query('SELECT * FROM outbox_events WHERE attempts=1 AND published_at IS NULL')).length,
      1,
    );
    await db.query('UPDATE outbox_events SET next_attempt_at=now()');
    await admin.connect();
    created = await admin.createTopics({ topics: [{ topic, numPartitions: 1, replicationFactor: 1 }] });
    assert.ok(created);
    await producer.connect();
    const malformed = Buffer.from('{broken');
    const altered = { eventId: event.eventId, authTag: event.authTag, payload: { ...event.payload, fee: 0 } };
    // Three invalid records, one valid replay, then two pending outbox events.
    const inputs = [malformed, null, Buffer.from(JSON.stringify(altered)), Buffer.from(JSON.stringify(event))];
    const pending = await query('SELECT event_id FROM outbox_events WHERE published_at IS NULL');
    assert.equal(pending.length, 2);
    await producer.send({ topic, messages: inputs.map((value) => ({ value })) });
    const expected = BigInt(inputs.length + pending.length);
    online = true;
    const offset = async () => (await admin.fetchOffsets({ groupId, topics: [topic] }))[0].partitions[0].offset;
    await eventually(
      async () => (await offset()) === expected.toString(),
      'poison isolation followed by duplicate',
    );
    const quarantined = await query(
      `SELECT message_offset,raw_value,reason,attempts
            FROM payment_quarantine WHERE consumer_name=$1 AND topic=$2 AND partition_id=0
            ORDER BY message_offset`,
      [groupId, topic],
    );
    assert.deepEqual(
      quarantined.map((q) => [q.message_offset, q.raw_value, q.attempts]),
      [
        ['0', malformed, 1],
        ['1', null, 1],
        ['2', Buffer.from(JSON.stringify(altered)), 1],
      ],
    );
    assert.deepEqual(
      quarantined.map((q) => q.reason),
      ['Invalid payment JSON', 'Empty payment event', 'Invalid payment event payload'],
    );
    assert.deepEqual(
      await query(
        `SELECT settled_count, settled_amount, settled_fee FROM payment_event_aggregates WHERE consumer_name=$1`,
        [groupId],
      ),
      [{ settled_count: '2', settled_amount: '10000', settled_fee: '1040' }],
    );
    assert.equal((await query('SELECT * FROM outbox_events WHERE published_at IS NULL')).length, 0);

    const events = app.get(PaymentEventConsumer);
    const group = groupId + '-replay';
    const reset = { group, topic, partition: 0, offset: '0', value: Buffer.from(JSON.stringify(event)) };
    const handlers = {
      consume: (g, v) => events.consume(g, v),
      active: () => true,
      heartbeat: async () => {},
      quarantine: async () => assert.fail('unexpected quarantine'),
      commit: async () => {
        throw Error('lost offset');
      },
    };
    await assert.rejects(deliver(reset, handlers), /lost offset/);
    const restarted = new PaymentEventConsumer(db);
    await deliver(reset, {
      ...handlers,
      consume: (g, v) => restarted.consume(g, v),
      commit: async (n) => assert.equal(n, '1'),
    });
    assert.equal(
      (await query(`SELECT settled_count FROM payment_event_aggregates WHERE consumer_name=$1`, [group]))[0]
        .settled_count,
      '1',
    );
    const refund = await app.get(PaymentLedgerService).refund(event.payload.contract_id);
    const message = { eventId: refund.eventId, payload: refund.payload, authTag: refund.authTag };
    await assert.rejects(events.consume('out-of-order', message), SettlementPending);
    const early = { ...reset, group: 'out-of-order', value: Buffer.from(JSON.stringify(message)) };
    const quarantine = {
      ...handlers,
      sleep: async () => {},
      quarantine: (record, reason, attempts) => events.quarantine(record, reason, attempts),
    };
    // Re-delivery after a lost offset ACK must preserve a single quarantine record.
    await assert.rejects(deliver(early, quarantine), /lost offset/);
    await deliver(early, { ...quarantine, commit: async (n) => assert.equal(n, '1') });
    await assert.rejects(events.replayQuarantined(early.group, topic, 0, '0'), SettlementPending);
    assert.deepEqual(
      await query(`SELECT reason,attempts,replayed_at FROM payment_quarantine WHERE consumer_name=$1`, [
        early.group,
      ]),
      [{ reason: 'settlement_pending', attempts: 5, replayed_at: null }],
    );
    assert.equal(await events.consume('out-of-order', event), 'applied');
    assert.equal(await restarted.replayQuarantined(early.group, topic, 0, '0'), 'applied');
    assert.equal(
      (
        await query('SELECT 1 FROM payment_quarantine WHERE consumer_name=$1 AND replayed_at IS NOT NULL', [
          early.group,
        ])
      ).length,
      1,
    );
    assert.deepEqual(
      await query('SELECT settled_count, refunded_count FROM payment_event_aggregates WHERE consumer_name=$1', [
        early.group,
      ]),
      [{ settled_count: '1', refunded_count: '1' }],
    );
    assert.equal(await events.consume('out-of-order', message), 'duplicate');
    await eventually(async () => (await offset()) === (expected + 1n).toString(), 'refund offset');
    assert.deepEqual(
      await query(
        `SELECT refunded_count,refunded_amount,refunded_fee
            FROM payment_event_aggregates WHERE consumer_name=$1`,
        [groupId],
      ),
      [{ refunded_count: '1', refunded_amount: '5000', refunded_fee: '520' }],
    );
    assert.equal(await events.replayQuarantined(early.group, topic, 0, '0'), 'duplicate');
  } finally {
    await Promise.all([app?.close(), producer.disconnect(), db.end()]);
    try {
      if (created) {
        try {
          if (online) await admin.deleteGroups([groupId]);
        } finally {
          await admin.deleteTopics({ topics: [topic] });
        }
      }
    } finally {
      await admin.disconnect();
    }
  }
});

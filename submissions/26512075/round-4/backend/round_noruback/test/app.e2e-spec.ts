import { Test, TestingModule } from '@nestjs/testing';
import { INestApplication } from '@nestjs/common';
import request from 'supertest';
import { App } from 'supertest/types.js';
import { AppModule } from './../src/app.module.js';
import { randomBytes, randomUUID } from 'node:crypto';
import type { Pool } from 'pg';
import { signSyntheticContract } from '../src/contracts/synthetic-contract.fixture.js';
import { DatabaseService } from '../src/database/database.service.js';
import { PaymentWorkflowService } from '../src/payment/payment-workflow.service.js';
import { PAYMENT_DB_POOL } from '../src/payment/payment.service.js';
import { PaymentLedgerService } from '../src/payment/ledger/payment-ledger.service.js';
import { PaymentEventConsumer } from '../src/payment/consumers/payment-event.consumer.js';

describe('AppController (e2e)', () => {
  let app: INestApplication<App>;
  const keys = {
    'e2e-buyer': randomBytes(32).toString('hex'),
    'e2e-seller': randomBytes(32).toString('hex'),
  };

  beforeEach(async () => {
    vi.stubEnv('KAFKA_BROKERS', '');
    vi.stubEnv('PAYMENT_SIMULATION_KEYS', JSON.stringify(keys));
    const moduleFixture: TestingModule = await Test.createTestingModule({
      imports: [AppModule],
    }).compile();

    app = moduleFixture.createNestApplication();
    await app.init();
  });

  it('/ (GET)', () => {
    return request(app.getHttpServer())
      .get('/')
      .expect(200)
      .expect('Hello World!');
  });

  it('exposes only implemented outbox reads', async () => {
    const http = request(app.getHttpServer());
    await http.get('/outbox/not-a-uuid').expect(400);
    const id = randomUUID();
    await http.get('/outbox/' + id).expect(404);
    await http.post('/outbox').expect(404);
    await http.patch('/outbox/' + id).expect(404);
    await http.delete('/outbox/' + id).expect(404);
    for (const path of ['/cache', '/contracts']) {
      await http.get(path).expect(404);
      await http.post(path).expect(404);
    }
  });

  it('enforces the payment minimum at the service, database and consumer boundaries', async () => {
    const pool = app.get<Pool>(PAYMENT_DB_POOL);
    const ledger = app.get(PaymentLedgerService);
    const consumer = app.get(PaymentEventConsumer);
    const id = randomUUID();
    const contract = { contractId: id, contractHash: id, wrapper: { id } };
    for (const amount of [1, 16]) {
      await expect(ledger.recordPaid({ ...contract, amount: BigInt(amount) })).rejects.toThrow('at least 17');
    }
    const client = await pool.connect();
    try {
      await client.query('BEGIN');
      await expect(client.query(
        "INSERT INTO public.payment_trades VALUES ($1, $1, $1, '{}'::jsonb, 16, 1, 'paid')", [id],
      )).rejects.toMatchObject({ code: '23514', constraint: 'payment_trades_minimum_amount' });
    } finally {
      try { await client.query('ROLLBACK'); } finally { client.release(); }
    }
    expect(await ledger.recordPaid({ ...contract, amount: 17n })).toMatchObject({ fee: 1n });
    const event = await ledger.settle(id);
    try {
      const { eventId, payload, authTag } = event;
      for (const invalid of [{ amount: 1 }, { amount: 16 }, { fee: 0 }]) {
        await expect(consumer.consume(id, { eventId, authTag, payload: { ...payload, ...invalid } }))
          .rejects.toThrow('Invalid payment event payload');
      }
      expect(await consumer.consume(id, { eventId, payload, authTag })).toBe('applied');
      const http = request(app.getHttpServer());
      const result = await http.get('/outbox/' + eventId).expect(200);
      expect(result.body).toMatchObject({ event_id: eventId, created_at: expect.any(String) });
      const list = await http.get('/outbox').expect(200);
      expect(list.body).toContainEqual(result.body);
    } finally {
      const { eventId, payload, authTag } = await ledger.refund(id);
      await consumer.consume(id, { eventId, payload, authTag });
    }
  });

  it('reads inventory and settles, replays, and refunds a simulated contract in payment_lab', async () => {
    const id = `e2e-${randomUUID()}`;
    await expect(app.get(DatabaseService).findInventoryBySku(id)).resolves.toBeNull();
    const workflow = app.get(PaymentWorkflowService);
    const pool = app.get<Pool>(PAYMENT_DB_POOL);
    const migration = await pool.query(
      "SELECT current_database() AS db, version FROM public.payment_schema_migrations WHERE version = $1",
      ['013_payment_ledger'],
    );
    expect(migration.rows).toEqual([{ db: 'payment_lab', version: '013_payment_ledger' }]);
    const agreement = {
      agreementId: id, contractId: id, buyer: 'e2e-buyer', seller: 'e2e-seller',
      agreedAt: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'), amount: 1000, currency: 'credits',
    };
    const input = {
      agreement, wrapper: signSyntheticContract(agreement, keys),
      mandate: { auto_limit: 1000, trusted: [agreement.seller], blocked: [] },
    };
    const balances = await workflow.readBalances();
    const result = await workflow.checkout(input);
    try {
      expect(result).toMatchObject({
        status: 'settled', payment: { mode: 'simulation', txnId: id },
        transaction: { amount: 1000n, fee: 30n },
      });
      expect(await workflow.checkout(input)).toEqual(result);
    } finally {
      await workflow.refund(id);
    }
    const refunded = await workflow.refund(id);
    expect(refunded.status).toBe('refunded');
    expect(refunded.entries).toHaveLength(6);
    expect(refunded.events.map(e => e.eventType)).toEqual(['settled', 'refunded']);
    for (const account of ['user', 'seller', 'platform']) {
      const net = refunded.entries.filter(entry => entry.account === account)
        .reduce((sum, entry) => sum + entry.delta, 0n);
      expect(net).toBe(0n);
    }
    expect(Object.keys(balances).sort((a, b) => a.localeCompare(b))).toEqual(['platform', 'seller', 'user']);
    const outbox = await pool.query(
      'SELECT event_id FROM public.outbox_events JOIN public.transaction_events USING (event_id) WHERE txn_id = $1',
      [id],
    );
    expect(outbox.rows.map(row => row.event_id).sort((a, b) => a.localeCompare(b))).toEqual(refunded.events.map(e => e.eventId).sort((a, b) => a.localeCompare(b)));
  });

  afterEach(async () => {
    await app?.close();
    vi.unstubAllEnvs();
  });
});

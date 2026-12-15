import { Test } from '@nestjs/testing';
import { PAYMENT_DB_POOL } from '../payment/db/payment-database.module.js';
import { OutboxModule } from './outbox.module.js';
import { OutboxService } from './outbox.service.js';

const pending = { event_id: 'stable-id', attempts: 1, payload: { event: 'settled' }, auth_tag: 'signed' };
const update = expect.stringContaining('published_at = CASE');

async function setup() {
  const query = vi.fn().mockResolvedValue({ rows: [] });
  const release = vi.fn();
  const module = await Test.createTestingModule({ imports: [OutboxModule] })
    .overrideProvider(PAYMENT_DB_POOL)
    .useValue({ connect: async () => ({ query, release }), end: vi.fn() })
    .compile();
  return { module, service: module.get(OutboxService), query, release };
}

describe('OutboxService', () => {
  it('returns false when no event is eligible', async () => {
    const { module, service, query, release } = await setup();
    const publish = vi.fn();
    try {
      expect(await service.publishNext({ publish })).toBe(false);
      expect(publish).not.toHaveBeenCalled();
      expect(query).not.toHaveBeenCalledWith(update, expect.anything());
      expect(release).toHaveBeenCalled();
    } finally {
      await module.close();
    }
  });

  it('records failed delivery and retries the same event ID after acknowledgement', async () => {
    const { module, service, query } = await setup();
    const message = { eventId: pending.event_id, payload: pending.payload, authTag: pending.auth_tag };
    query.mockImplementation(async (sql: string) => ({
      rowCount: 1, rows: sql.includes('WITH candidate') ? [pending] : [],
    }));
    const publish = vi.fn()
      .mockRejectedValueOnce(new Error('broker unavailable'))
      .mockImplementationOnce(async () => {
        expect(query).not.toHaveBeenCalledWith(update, [pending.event_id, true, 5]);
      });
    try {
      await expect(service.publishNext({ publish })).rejects.toThrow('broker unavailable');
      expect(query).toHaveBeenCalledWith(update, [pending.event_id, false, 5]);
      expect(query).toHaveBeenLastCalledWith('COMMIT');
      expect(await service.publishNext({ publish })).toBe(true);
      expect(publish.mock.calls).toEqual([[message], [message]]);
      expect(query).toHaveBeenCalledWith(update, [pending.event_id, true, 5]);
      expect(query).toHaveBeenLastCalledWith('COMMIT');
    } finally {
      await module.close();
    }
  });

  it('rolls back when recording the acknowledgement fails', async () => {
    const { module, service, query, release } = await setup();
    query.mockImplementation(async (sql: string) => {
      if (sql.includes('published_at = CASE')) throw new Error('connection lost');
      return { rowCount: 1, rows: sql.includes('WITH candidate') ? [pending] : [] };
    });
    const publish = vi.fn().mockResolvedValue(undefined);
    try {
      await expect(service.publishNext({ publish })).rejects.toThrow('connection lost');
      expect(publish).toHaveBeenCalledOnce();
      expect(query).toHaveBeenLastCalledWith('ROLLBACK');
      expect(release).toHaveBeenCalled();
    } finally {
      await module.close();
    }
  });
});

import { Inject, Injectable, Logger, NotFoundException } from '@nestjs/common';
import { setTimeout as delay } from 'node:timers/promises';
import type { Pool } from 'pg';
import { PAYMENT_DB_POOL } from '../payment/db/payment-database.module.js';
import { OutboxPublisher, type PaymentEventBroker } from './outbox-publisher.js';

export interface OutboxEntry {
  event_id: string;
  created_at: Date;
  published_at: Date | null;
  attempts: number;
  next_attempt_at: Date | null;
  error_code: string | null;
}

const outboxSelect = `
  SELECT o.event_id, o.created_at, o.published_at, o.attempts, a.error_code,
         CASE WHEN o.published_at IS NULL THEN o.next_attempt_at END AS next_attempt_at
  FROM public.outbox_events o
  LEFT JOIN public.payment_outbox_attempts a
    ON a.event_id = o.event_id AND a.attempt_no = o.attempts AND a.stage = 'delivery_failed'`;

@Injectable()
export class OutboxService {
  private readonly logger = new Logger(OutboxService.name);

  constructor(@Inject(PAYMENT_DB_POOL) private readonly pool: Pool) {}

  /** The broker must resolve publish() only after it receives an acknowledgement. */
  publishNext(broker: PaymentEventBroker): Promise<boolean> {
    return new OutboxPublisher(this.pool, broker).publishNext();
  }

  async publishUntilStopped(broker: PaymentEventBroker, signal: AbortSignal): Promise<void> {
    while (!signal.aborted) {
      try {
        if (await this.publishNext(broker)) continue;
      } catch (error) {
        this.logger.error('Outbox publish failed', error instanceof Error ? error.stack : undefined);
      }
      // Finish recording any in-flight ACK or failure, but do not wait for another poll.
      if (signal.aborted) return;
      await delay(500, undefined, { signal }).catch((error: unknown) => {
        if (!signal.aborted) throw error;
      });
    }
  }

  async findAll(): Promise<OutboxEntry[]> {
    const { rows } = await this.pool.query<OutboxEntry>(
      `${outboxSelect} ORDER BY o.created_at DESC, o.event_id DESC LIMIT 100`,
    );
    return rows;
  }

  async findOne(id: string): Promise<OutboxEntry> {
    const { rows } = await this.pool.query<OutboxEntry>(
      `${outboxSelect} WHERE o.event_id = $1`,
      [id],
    );
    if (!rows[0]) throw new NotFoundException('Outbox event not found');
    return rows[0];
  }
}

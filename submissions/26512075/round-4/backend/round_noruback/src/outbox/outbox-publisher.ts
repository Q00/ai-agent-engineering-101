import { Inject, Injectable } from '@nestjs/common';
import type { Pool } from 'pg';
import type { PaymentEventPayload } from '../payment/ledger/payment-ledger.service.js';
import { PAYMENT_DB_POOL } from '../payment/db/payment-database.module.js';

export const PAYMENT_EVENT_BROKER = Symbol('PAYMENT_EVENT_BROKER');

export const OUTBOX_PUBLISH_TIMEOUT_MS = 10_000;

class PublishTimeoutError extends Error {
    constructor() {
        super(`Broker acknowledgement timed out after ${OUTBOX_PUBLISH_TIMEOUT_MS} ms`);
    }
}

export interface PaymentOutboxMessage {
    eventId: string;
    payload: PaymentEventPayload;
    authTag: string;
}

export interface PaymentEventBroker {
    publish(message: PaymentOutboxMessage): Promise<void>;
}

interface OutboxRow {
    attempts: number;
    event_id: string;
    payload: PaymentEventPayload;
    auth_tag: string;
}

@Injectable()
export class OutboxPublisher {
    constructor(
        @Inject(PAYMENT_DB_POOL) private readonly pool: Pool,
        @Inject(PAYMENT_EVENT_BROKER) private readonly broker: PaymentEventBroker,
    ) {}

    private async publishWithTimeout(message: PaymentOutboxMessage): Promise<void> {
        let timer: NodeJS.Timeout | undefined;
        const deadline = new Promise<never>((_, reject) => {
            timer = setTimeout(() => reject(new PublishTimeoutError()), OUTBOX_PUBLISH_TIMEOUT_MS);
        });
        try {
            await Promise.race([this.broker.publish(message), deadline]);
        } finally {
            clearTimeout(timer);
        }
    }

    async publishNext(): Promise<boolean> {
        const client = await this.pool.connect();
        let txnOpen = false;
        let discardConn = false;
        try {
            // Autocommit the attempt before contacting the broker, so a crash leaves a durable start.
            const { rows: [pending] } = await client.query<OutboxRow>(`
                WITH candidate AS (
                    SELECT o.event_id
                    FROM public.outbox_events o
                    JOIN public.transaction_events e USING (event_id)
                    WHERE o.published_at IS NULL AND o.next_attempt_at <= now()
                      AND NOT EXISTS (
                          SELECT 1 FROM public.payment_outbox_holds h WHERE h.event_id = o.event_id
                      )
                      AND (e.event_type <> 'refunded' OR EXISTS (
                          SELECT 1 FROM public.transaction_events settlement
                          JOIN public.outbox_events sent USING (event_id)
                          WHERE settlement.txn_id = e.txn_id AND settlement.event_type = 'settled'
                            AND sent.published_at IS NOT NULL
                      ))
                    ORDER BY o.next_attempt_at, o.created_at, o.event_id
                    LIMIT 1 FOR UPDATE OF o SKIP LOCKED
                ), claimed AS (
                    UPDATE public.outbox_events o
                    SET attempts = o.attempts + 1, next_attempt_at = clock_timestamp() + interval '5 seconds'
                    FROM candidate WHERE o.event_id = candidate.event_id
                    RETURNING o.event_id, o.attempts
                ), started AS (
                    INSERT INTO public.payment_outbox_attempts (event_id, attempt_no, stage)
                    SELECT event_id, attempts, 'started' FROM claimed
                    RETURNING event_id, attempt_no
                )
                SELECT e.event_id, e.payload, e.auth_tag, started.attempt_no AS attempts
                FROM started JOIN public.transaction_events e USING (event_id)
            `);
            if (!pending) return false;

            await client.query('BEGIN');
            txnOpen = true;
            // Hold the row through delivery. An expired claim may have been taken over
            // while this worker was paused between its two transactions.
            const current = await client.query(
                `SELECT event_id FROM public.outbox_events
                 WHERE event_id = $1 AND attempts = $2 AND published_at IS NULL FOR UPDATE`,
                [pending.event_id, pending.attempts],
            );
            if (!current.rowCount) {
                await client.query('COMMIT');
                txnOpen = false;
                return false;
            }

            const message = { eventId: pending.event_id, payload: pending.payload, authTag: pending.auth_tag };
            let result: { acknowledged: true } | { acknowledged: false; error: unknown; code: string };
            try {
                await this.publishWithTimeout(message);
                result = { acknowledged: true };
            } catch (error) {
                const code = error instanceof PublishTimeoutError ? 'broker_publish_timeout' : 'broker_publish_failed';
                result = { acknowledged: false, error, code };
            }

            // Failed deliveries wait 5, 10, 20, ... seconds, up to five minutes.
            const retrySeconds = Math.min(300, 5 * 2 ** Math.min(pending.attempts - 1, 6));
            await client.query(`
                UPDATE public.outbox_events SET
                    published_at = CASE WHEN $2::boolean THEN clock_timestamp() END,
                    next_attempt_at = CASE WHEN $2 THEN next_attempt_at
                        ELSE clock_timestamp() + $3 * interval '1 second' END
                WHERE event_id = $1
            `, [message.eventId, result.acknowledged, retrySeconds]);
            await client.query(`
                INSERT INTO public.payment_outbox_attempts (event_id, attempt_no, stage, error_code)
                VALUES ($1, $2, $3, $4)
            `, [message.eventId, pending.attempts, result.acknowledged ? 'published' : 'delivery_failed',
                result.acknowledged ? null : result.code]);
            await client.query('COMMIT');
            txnOpen = false;
            if (!result.acknowledged) throw result.error;
            return true;
        } catch (error) {
            if (txnOpen) {
                try {
                    await client.query('ROLLBACK');
                } catch {
                    discardConn = true;
                }
            }
            throw error;
        } finally {
            client.release(discardConn);
        }
    }
}

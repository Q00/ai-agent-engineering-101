import { BadRequestException, ConflictException, Inject, Injectable } from '@nestjs/common';
import type { Pool } from 'pg';
import { decodeEvent, SettlementPending, type PaymentRecord } from '../payment-delivery.js';
import { MIN_PAYMENT_AMOUNT } from '../payment-fee.js';
import { PAYMENT_DB_POOL } from '../db/payment-database.module.js';
import {
  canonicalizePaymentJson,
  isPaymentAuthTag,
  verifyPaymentEvent,
} from '../payment-event-auth.js';

type EventType = 'settled' | 'refunded';  




interface PaymentMessage {
    eventId: string;
    eventType:EventType;
    contractId: string;
    amount: number;
    fee: number;    
    payload: Record<string, unknown>;
    authTag: string;
}

interface OriginalEventRow {
    txn_id: string;
    event_type: string;
    payload:unknown;
    auth_tag: string;
}

const CANONICAL_UUID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;


function isRecord(value: unknown): value is Record<string, unknown> {
    return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function parsePaymentMessage(message: unknown): PaymentMessage {
    let envelope: unknown;
    try {
        envelope = JSON.parse(canonicalizePaymentJson(message));
    } catch {
        throw new BadRequestException('Payment Event Envelope: Invalid JSON format');
    }

    if (!isRecord(envelope) || Object.keys(envelope).length !== 3) {
        throw new BadRequestException('Payment Event Envelope: Invalid format');
    }

    const { eventId, payload, authTag } = envelope;

    if (typeof eventId !== 'string' || eventId.length !== 36 || !CANONICAL_UUID.test(eventId) || !isRecord(payload) || !isPaymentAuthTag(authTag)) {
        throw new BadRequestException('Invalid payment event envelope');
    }

    const { event: eventType, contract_id: contractId, amount, fee } = payload;

    const order = payload.market_settlement;
    const validFee = order === undefined
        ? typeof amount === 'number' && amount >= MIN_PAYMENT_AMOUNT && typeof fee === 'number' && fee > 0 && fee <= amount
        : isRecord(order) && order.amount === amount && typeof amount === 'number' && amount > 0 &&
          typeof order.shop_fee === 'number' && Number.isSafeInteger(order.shop_fee) && order.shop_fee >= 0 && order.shop_fee <= amount &&
          typeof order.buyer_fee === 'number' && Number.isSafeInteger(order.buyer_fee) && order.buyer_fee >= 0 &&
          fee === order.shop_fee + order.buyer_fee;
    if (
        payload.schema !== 'meshkit.transaction-event/v1' ||
        (eventType !== 'settled' && eventType !== 'refunded') ||
        typeof contractId !== 'string' || contractId.length === 0 ||
        typeof amount !== 'number' || !Number.isSafeInteger(amount) ||
        typeof fee !== 'number' || !Number.isSafeInteger(fee) || !validFee
    ) {
        throw new BadRequestException('Invalid payment event payload');
    }

    return { eventId, eventType, contractId, amount, fee, payload, authTag };
}

@Injectable()
export class PaymentEventConsumer {
    constructor(@Inject(PAYMENT_DB_POOL) private readonly pool: Pool) {}

    async quarantine(record: PaymentRecord, reason: string, attempts: number): Promise<void> {
        await this.pool.query(
            `INSERT INTO public.payment_quarantine
             (consumer_name, topic, partition_id, message_offset, raw_value, reason, attempts)
             VALUES ($1,$2,$3,$4,$5,$6,$7) ON CONFLICT DO NOTHING`,
            [record.group, record.topic, record.partition, record.offset, record.value, reason, attempts],
        );
    }

    async replayQuarantined(group: string, topic: string, partition: number, offset: string) {
        const key = [group, topic, partition, offset];
        const where = 'consumer_name=$1 AND topic=$2 AND partition_id=$3 AND message_offset=$4';
        const { rows: [entry] } = await this.pool.query<{raw_value: Buffer | null; replayed_at: Date | null}>(
            `SELECT raw_value, replayed_at FROM public.payment_quarantine WHERE ${where}`, key);
        if (!entry) throw new BadRequestException('Unknown quarantine entry');
        if (entry.replayed_at) return 'duplicate';
        // A crash before marking replayed is safe: consume deduplicates by event_id.
        const result = await this.consume(group, decodeEvent(entry.raw_value));
        await this.pool.query(`UPDATE public.payment_quarantine SET replayed_at=now()
            WHERE ${where} AND replayed_at IS NULL`, key);
        return result;
    }

    async consume(consumerName: string, message: unknown): Promise<'applied' | 'duplicate'> {
        if (
            typeof consumerName !== 'string' || consumerName.length > 128 ||
            // PostgreSQL text excludes NUL and unpaired UTF-16 surrogates.
            // oxlint-disable-next-line no-control-regex
            consumerName.trim().length === 0 || /[\u0000\ud800-\udfff]/u.test(consumerName)
        ) {
            throw new Error('Invalid payment consumer name');
        }

        const event = parsePaymentMessage(message);
        const secret = process.env.EVENT_HMAC_SECRET;
        if (!secret?.trim()) throw new Error('EVENT_HMAC_SECRET is required');
        const canonicalPayload = canonicalizePaymentJson(event.payload);
        const client = await this.pool.connect();

        let discardConn = false;
        try {
            await client.query('BEGIN ISOLATION LEVEL READ COMMITTED');
            const { rows:[original] } = await client.query<OriginalEventRow>(
                `SELECT txn_id, event_type, payload, auth_tag FROM public.transaction_events
                 WHERE event_id = $1`,
                [event.eventId],
            );
            
            if (
                !original || original.txn_id !== event.contractId || original.event_type !== event.eventType ||
                original.auth_tag !== event.authTag || canonicalizePaymentJson(original.payload) !== canonicalPayload
            ) {
                throw new ConflictException('Payment event does not match its stored original');
            }

            // If even the stored original fails HMAC verification, stop this partition.
            if (!verifyPaymentEvent(event.payload, event.authTag, secret)) {
                throw new Error('Stored payment event signature verification failed');
            }
            if (event.eventType === 'refunded') {
                const applied = await client.query(
                    `SELECT 1 FROM public.processed_events p JOIN public.transaction_events e USING (event_id)
                     WHERE p.consumer_name=$1 AND e.txn_id=$2 AND e.event_type='settled'
                       AND e.event_id=$3`,
                    [consumerName, event.contractId, event.payload.reverses_event_id],
                );
                if (!applied.rowCount) throw new SettlementPending();
            }

            const { rowCount } = await client.query(
                `INSERT INTO public.processed_events (consumer_name, event_id)
                 VALUES ($1, $2)
                 ON CONFLICT (consumer_name, event_id) DO NOTHING
                 RETURNING event_id
                `, [consumerName, event.eventId],
            );

            if (rowCount === 0) {
                await client.query('COMMIT');
                return 'duplicate';
            }

            const phase = event.eventType === 'settled' ? 'settled' : 'refunded';

            await client.query(
                `INSERT INTO public.payment_event_aggregates AS totals
                  (consumer_name, ${phase}_count, ${phase}_amount, ${phase}_fee)
                 VALUES ($1, 1, $2, $3)
                 ON CONFLICT (consumer_name) DO UPDATE SET
                     ${phase}_count = totals.${phase}_count + EXCLUDED.${phase}_count,
                     ${phase}_amount = totals.${phase}_amount + EXCLUDED.${phase}_amount,
                     ${phase}_fee = totals.${phase}_fee + EXCLUDED.${phase}_fee,
                     updated_at = clock_timestamp()
                `, [consumerName, String(event.amount), String(event.fee)],
            )

            await client.query('COMMIT');
            return 'applied';
            } catch (e) {
            try {
                await client.query('ROLLBACK');
            } catch {
                discardConn = true;
            }
            throw e;
            } finally {
            client.release(discardConn);
            }
    }
}

  









import {
    BadRequestException, ConflictException, Inject, Injectable, NotFoundException
} from '@nestjs/common';

import { createHash, randomUUID } from 'crypto';
import type { Pool, PoolClient } from 'pg';
import { PAYMENT_DB_POOL } from '../payment.service.js';
import { signPaymentEvent } from '../payment-event-auth.js';
import { MIN_PAYMENT_AMOUNT, roundedFee } from '../payment-fee.js';

type Account = 'user' | 'seller' | 'platform';
type Phase = 'settlement' | 'refund';
type EventType = 'settled' | 'refunded';
type PaymentStatus = 'paid' | EventType;


export interface PaymentTradeItem {
    sku: string;
    inventory_unit: string;
    quantity: number;
}

export interface ConfirmedMarketSettlement extends PaymentTradeItem {
    market: string;
    chain: string;
    order_id: string;
    checkout_hash: string;
    shop_fee: number;
    buyer_fee: number;
    amount: number;
}

export interface VerifiedPaymentContract {
    contractId: string;
    contractHash: string;
    wrapper: unknown;
    item?: PaymentTradeItem;
    amount: bigint;
}

export interface RecordedPayment {
    txnId: string;
    contractId: string;
    contractHash: string;
    amount: bigint;
    fee: bigint;
    status: PaymentStatus;
}

interface EventBase {
    schema: 'meshkit.transaction-event/v1';
    market_settlement?: ConfirmedMarketSettlement;
    contract_id: string;
    contract_hash: string;
    amount: number;
    fee: number;
}

export type PaymentEventPayload = EventBase & (
    | { event: 'settled'; settled_at: number }
    | { event: 'refunded'; refunded_at: number; reverses_event_id: string }
);



export interface PaymentLedgerEvent {
  eventId: string;
  eventType: EventType;
  payload: PaymentEventPayload;
  authTag: string;
}

export interface PaymentLedgerEntry {
  phase: Phase;
  account: Account;
  delta: bigint;
}

export interface PaymentLedgerSnapshot extends RecordedPayment {
  wrapper: unknown;
  entries: PaymentLedgerEntry[];
  events: PaymentLedgerEvent[];
}

interface PaymentRow {
  txn_id: string;
  contract_id: string;
  contract_hash: string;
  contract_wrapper: unknown;
  amount: string;
  fee: string;
  status: PaymentStatus;
}

interface EventRow {
  event_id: string;
  event_type: EventType;
  payload: PaymentEventPayload;
  auth_tag: string;
}

interface EntryRow {
  phase: Phase;
  account: Account;
  delta: string;
}

type LedgerMove = Omit<PaymentLedgerEntry, 'phase'>;

const MAX_EVENT_AMOUNT = BigInt(Number.MAX_SAFE_INTEGER);
const PAYMENT_COLUMNS = `txn_id, contract_id, contract_hash, contract_wrapper,
                         amount::text, fee::text, status`;

function paymentFromRow(row: PaymentRow): RecordedPayment {
  return {
    txnId: row.txn_id,
    contractId: row.contract_id,
    contractHash: row.contract_hash,
    amount: BigInt(row.amount),
    fee: BigInt(row.fee),
    status: row.status,
  };
}

function eventFromRow(row: EventRow): PaymentLedgerEvent {
  return {
    eventId: row.event_id,
    eventType: row.event_type,
    payload: row.payload,
    authTag: row.auth_tag,
  };
}

@Injectable()
export class PaymentLedgerService {
    constructor(@Inject(PAYMENT_DB_POOL) private readonly pool: Pool) {}

    recordPaid(contract: VerifiedPaymentContract): Promise<RecordedPayment> {
        return this.inTransaction('BEGIN', client => this.writePaid(client, contract));
    }

    recordMarketSettlement(order: ConfirmedMarketSettlement): Promise<PaymentLedgerEvent> {
        const key = JSON.stringify([order.market, order.chain, order.order_id]);
        const txnId = 'market:' + createHash('sha256').update(key).digest('hex');
        return this.inTransaction('BEGIN', async client => {
            await this.writePaid(client, {
                contractId: txnId, contractHash: order.checkout_hash, wrapper: order, amount: BigInt(order.amount),
                item: { sku: order.sku, inventory_unit: order.inventory_unit, quantity: order.quantity },
            }, order);
            const inserted = await client.query(`INSERT INTO public.payment_market_orders (market,chain,order_id,txn_id)
                VALUES ($1,$2,$3,$4) ON CONFLICT (market,chain,order_id) DO NOTHING`,
                [order.market, order.chain, order.order_id, txnId]);
            if (!inserted.rowCount) {
                const same = await client.query(`SELECT 1 FROM public.payment_market_orders
                    WHERE (market,chain,order_id,txn_id)=($1,$2,$3,$4)`, [order.market, order.chain, order.order_id, txnId]);
                if (!same.rowCount) throw new ConflictException('Market order belongs to a different payment');
            }
            return this.postOnClient(client, txnId, 'settled', order);
        });
    }

    private async writePaid(client: PoolClient, contract: VerifiedPaymentContract, order?: ConfirmedMarketSettlement): Promise<RecordedPayment> {
        const { contractId, contractHash, amount } = contract;

        const minimum = order ? 1 : MIN_PAYMENT_AMOUNT;
        if (amount < BigInt(minimum) || amount > MAX_EVENT_AMOUNT) {
            throw new BadRequestException(`Payment amount must be a safe integer of at least ${minimum} credits`);
        }

        const wrapper = JSON.stringify(contract.wrapper);
        if (wrapper === undefined || wrapper === 'null') {
            throw new BadRequestException('Original contract wrapper is required');
        }

        const inserted = await client.query<PaymentRow>(
            `INSERT INTO public.payment_trades (txn_id, contract_id, contract_hash, contract_wrapper, amount, fee, status, market_confirmed)
             VALUES ($1, $1, $2, $3::jsonb, $4, $5, 'paid', $6) ON CONFLICT DO NOTHING RETURNING ${PAYMENT_COLUMNS}`,
            [contractId, contractHash, wrapper, amount.toString(), order ? order.shop_fee + order.buyer_fee : roundedFee(amount).toString(), Boolean(order)],
        );
        const item = contract.item;
        if (inserted.rows[0]) {
            if (item) {
                await client.query(`INSERT INTO public.payment_trade_items (txn_id, sku, inventory_unit, quantity)
                    VALUES ($1,$2,$3,$4)`, [contractId, item.sku, item.inventory_unit, item.quantity]);
            }
            return paymentFromRow(inserted.rows[0]);
        }

        const existing = await client.query<PaymentRow & { same_wrapper: boolean }>(
            `SELECT ${PAYMENT_COLUMNS}, (contract_wrapper = $2::jsonb AND market_confirmed = $3) AS same_wrapper
             FROM public.payment_trades WHERE txn_id = $1 AND contract_id = $1`, [contractId, wrapper, Boolean(order)],
        );
        const row = existing.rows[0];
        if (!row || row.contract_hash !== contractHash || BigInt(row.amount) !== amount || !row.same_wrapper) {
            throw new ConflictException('Payment already exists with different contract values');
        }
        const { rows: [stored] } = await client.query<PaymentTradeItem>(
            'SELECT sku, inventory_unit, quantity FROM public.payment_trade_items WHERE txn_id=$1', [contractId],
        );
        if (stored?.sku !== item?.sku || stored?.inventory_unit !== item?.inventory_unit || stored?.quantity !== item?.quantity) {
            throw new ConflictException('Payment already exists with different item values');
        }
        return paymentFromRow(row);
    }

    settle(txnId: string): Promise<PaymentLedgerEvent> {
    return this.post(txnId, 'settled');
  }

  refund(txnId: string): Promise<PaymentLedgerEvent> {
    return this.post(txnId, 'refunded');
  }

  readTransaction(txnId: string): Promise<PaymentLedgerSnapshot> {
    return this.inTransaction('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY', async (client) => {
      const payment = await this.findPayment(client, txnId, false);
      const entries = await client.query<EntryRow>(
        `SELECT phase, account, delta::text FROM public.ledger_entries
         WHERE txn_id = $1 ORDER BY id`,
        [txnId],
      );
      const events = await client.query<EventRow>(
        `SELECT event_id, event_type, payload, auth_tag FROM public.transaction_events
         WHERE txn_id = $1
         ORDER BY CASE event_type WHEN 'settled' THEN 0 WHEN 'refunded' THEN 1 ELSE 2 END, event_id`,
        [txnId],
      );

      return {
        ...paymentFromRow(payment),
        wrapper: payment.contract_wrapper,
        entries: entries.rows.map(row => ({
          phase: row.phase,
          account: row.account,
          delta: BigInt(row.delta),
        })),
        events: events.rows.map(eventFromRow),
      };
    });
  }

  async readBalances(): Promise<Record<Account, bigint>> {
    const balances = await this.pool.query<{ account: Account; balance: string }>(
      'SELECT account, balance::text FROM public.ledger_balances',
    );
    const result = { user: 0n, seller: 0n, platform: 0n };
    for (const row of balances.rows) result[row.account] = BigInt(row.balance);
    return result;
  }

  private post(txnId: string, eventType: EventType): Promise<PaymentLedgerEvent> {
    return this.inTransaction('BEGIN', client => this.postOnClient(client, txnId, eventType));
  }

  private async postOnClient(client: PoolClient, txnId: string, eventType: EventType,
                             order?: ConfirmedMarketSettlement): Promise<PaymentLedgerEvent> {
      const row = await this.findPayment(client, txnId, true);
      const existing = await this.findEvent(client, txnId, eventType);
      if (existing) return eventFromRow(existing);

      const isSettlement = eventType === 'settled';
      const expected = isSettlement ? 'paid' : 'settled';
      if (row.status !== expected) {
        throw new ConflictException(`Cannot post ${eventType} from payment state ${row.status}`);
      }

      const { amount, fee } = paymentFromRow(row);
      if (amount > MAX_EVENT_AMOUNT) {
        throw new ConflictException('Stored payment amount exceeds safe JSON integer range');
      }

      const clock = Math.floor(Date.now() / 1000);
      const base: EventBase = {
        schema: 'meshkit.transaction-event/v1',
        contract_id: row.contract_id,
        contract_hash: row.contract_hash,
        amount: Number(amount),
        fee: Number(fee),
        ...(order && { market_settlement: order }),
      };
      const phase = isSettlement ? 'settlement' : 'refund';
      let moves: LedgerMove[];
      let payload: PaymentEventPayload;
      if (isSettlement) {
        moves = [
          { account: 'user', delta: -amount - BigInt(order?.buyer_fee ?? 0) },
          { account: 'seller', delta: amount - (order ? BigInt(order.shop_fee) : fee) },
          { account: 'platform', delta: fee },
        ];
        payload = { ...base, event: 'settled', settled_at: clock };
      } else {
        const settlement = await this.findEvent(client, txnId, 'settled');
        if (!settlement) throw new ConflictException('Original settlement event is missing');

        const original = await client.query<EntryRow>(
          `SELECT phase, account, delta::text FROM public.ledger_entries
           WHERE txn_id = $1 AND phase = 'settlement' ORDER BY id`,
          [txnId],
        );
        moves = original.rows.map(row => ({ account: row.account, delta: -BigInt(row.delta) }));
        payload = {
          ...base,
          ...(settlement.payload.market_settlement && { market_settlement: settlement.payload.market_settlement }),
          event: 'refunded',
          refunded_at: clock,
          reverses_event_id: settlement.event_id,
        };
      }

      if (moves.length !== 3 || moves.reduce((sum, move) => sum + move.delta, 0n) !== 0n) {
        throw new ConflictException('Payment ledger requires three balanced account movements');
      }
      const secret = process.env.EVENT_HMAC_SECRET;
      if (!secret) throw new Error('EVENT_HMAC_SECRET is required');

      const authTag = signPaymentEvent(payload, secret);
      const eventId = randomUUID();
      for (const move of moves) {
        await client.query(
          `INSERT INTO public.ledger_entries (txn_id, phase, account, delta)
           VALUES ($1, $2, $3, $4)`,
          [txnId, phase, move.account, move.delta.toString()],
        );
      }
      await client.query(
        `INSERT INTO public.transaction_events (event_id, txn_id, event_type, payload, auth_tag)
         VALUES ($1, $2, $3, $4::jsonb, $5)`,
        [eventId, txnId, eventType, JSON.stringify(payload), authTag],
      );
      await client.query('INSERT INTO public.outbox_events (event_id) VALUES ($1)', [eventId]);
      await client.query(
        'UPDATE public.payment_trades SET status = $2 WHERE txn_id = $1',
        [txnId, eventType],
      );

      return { eventId, eventType, payload, authTag };
  }

  private async findPayment(client: PoolClient, txnId: string, lock: boolean): Promise<PaymentRow> {
    const { rows } = await client.query<PaymentRow>(
      `SELECT ${PAYMENT_COLUMNS} FROM public.payment_trades
       WHERE txn_id = $1 ${lock ? 'FOR UPDATE' : ''}`,
      [txnId],
    );
    if (!rows[0]) throw new NotFoundException('Unknown payment transaction');
    return rows[0];
  }

  private async findEvent(
    client: PoolClient,
    txnId: string,
    eventType: EventType,
  ): Promise<EventRow | undefined> {
    const { rows } = await client.query<EventRow>(
      `SELECT event_id, event_type, payload, auth_tag FROM public.transaction_events
       WHERE txn_id = $1 AND event_type = $2`,
      [txnId, eventType],
    );
    return rows[0];
  }

  private async inTransaction<Result>(
    begin: string,
    execute: (client: PoolClient) => Promise<Result> ,
  ): Promise<Result> {
    
    const client = await this.pool.connect();
    let discardConn = false;

    try {
        await client.query(begin);
        const result = await execute(client);
        await client.query('COMMIT');
        return result;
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

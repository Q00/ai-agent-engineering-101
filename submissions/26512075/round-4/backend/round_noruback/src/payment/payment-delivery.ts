import { BadRequestException, ConflictException } from '@nestjs/common';

export class SettlementPending extends Error {
  constructor() {
    super('Settlement not yet applied for this consumer');
  }
}

export interface PaymentRecord {
  group: string;
  topic: string;
  partition: number;
  offset: string;
  value: Buffer | null;
}

interface Delivery {
  active(): boolean;
  heartbeat(): Promise<void>;
  sleep(ms: number): Promise<void>;
  consume(group: string, message: unknown): Promise<unknown>;
  quarantine(record: PaymentRecord, reason: string, attempts: number): Promise<void>;
  commit(next: string): Promise<void>;
}

export function decodeEvent(value: Buffer | null): unknown {
  if (!value) throw new BadRequestException('Empty payment event');
  try {
    return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(value));
  } catch {
    throw new BadRequestException('Invalid payment JSON');
  }
}

// Only confirmed input failures are terminal. DB, network and configuration errors
// escape without advancing the partition, including a failed quarantine insert.
export async function deliver(record: PaymentRecord, handlers: Delivery): Promise<boolean> {
  for (let attempts = 1; ; attempts++) {
    if (!handlers.active()) return false;
    try {
      await handlers.consume(record.group, decodeEvent(record.value));
    } catch (err) {
      if (!handlers.active()) return false;
      if (err instanceof SettlementPending && attempts < 5) {
        await handlers.heartbeat();
        await handlers.sleep(200 * attempts);
        continue;
      }
      if (!(
        err instanceof BadRequestException ||
        err instanceof ConflictException ||
        err instanceof SettlementPending
      )) {
        throw err;
      }
      const reason = err instanceof SettlementPending ? 'settlement_pending' : err.message;
      await handlers.quarantine(record, reason, attempts);
    }
    if (!handlers.active()) return false;
    await handlers.heartbeat();
    if (!handlers.active()) return false;
    await handlers.commit((BigInt(record.offset) + 1n).toString());
    return true;
  }
}

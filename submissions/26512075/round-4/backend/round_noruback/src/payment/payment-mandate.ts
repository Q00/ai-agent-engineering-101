import { createHash } from 'node:crypto';
import { MIN_PAYMENT_AMOUNT } from './payment-fee.js';



export interface PaymentMandate {
  auto_limit: number;
  trusted: readonly string[];
  blocked: readonly string[];
}

export interface PaymentApproval {
  decision: 'yes' | 'no';
  contractId: string;
  contractHash: string;
  amount: string;
  mandateHash: string;
  decidedAt: string;
}

interface PaymentContract {
  contractId: string;
  contractHash: string;
  seller: string;
  amount: bigint;
}

type PaymentRoute = 'auto' | 'confirm' | 'reject';

function isSellerList(value: unknown): value is readonly string[] {
  if (!Array.isArray(value)) return false;

  for (const seller of value) {
    if (typeof seller !== 'string' || seller.trim().length === 0) return false;
  }
  return true;
}

function validateMandate(mandate: unknown): asserts mandate is PaymentMandate {
  if (!mandate || typeof mandate !== 'object' || Array.isArray(mandate)) {
    throw new Error('INVALID_PAYMENT_MANDATE');
  }

  const { auto_limit, trusted, blocked } = mandate as Record<string, unknown>;
  if (typeof auto_limit !== 'number' || !Number.isSafeInteger(auto_limit) || auto_limit < 0) {
    throw new Error('INVALID_PAYMENT_MANDATE');
  }
  if (!isSellerList(trusted) || !isSellerList(blocked)) {
    throw new Error('INVALID_PAYMENT_MANDATE');
  }
}

export function routePayment(contract: PaymentContract, mandate: PaymentMandate): PaymentRoute {
  validateMandate(mandate);
  if (typeof contract.amount !== 'bigint' || contract.amount <= 0n) {
    throw new Error('INVALID_PAYMENT_AMOUNT');
  }
  if (typeof contract.seller !== 'string' || contract.seller.trim().length === 0) {
    throw new Error('INVALID_PAYMENT_SELLER');
  }
  if (mandate.blocked.includes(contract.seller)) return 'reject';
  if (contract.amount < BigInt(MIN_PAYMENT_AMOUNT)) return 'reject';
  if (mandate.trusted.includes(contract.seller) && contract.amount <= BigInt(mandate.auto_limit)) {
    return 'auto';
  }
  return 'confirm';
}

export function paymentMandateHash(mandate: PaymentMandate): string {
  validateMandate(mandate);
  const { auto_limit, trusted, blocked } = mandate;
  const encoded = JSON.stringify({ auto_limit, trusted, blocked });
  return createHash('sha256').update(encoded, 'utf8').digest('hex');
}

export function approvalMatches(
  contract: PaymentContract,
  mandate: PaymentMandate,
  approval: PaymentApproval | null | undefined,
  now: Date = new Date(),
): boolean {
  if (
    approval?.decision !== 'yes' ||
    approval.contractId !== contract.contractId ||
    approval.contractHash !== contract.contractHash ||
    approval.amount !== contract.amount.toString() ||
    approval.mandateHash !== paymentMandateHash(mandate) ||
    typeof approval.decidedAt !== 'string'
  ) {
    return false;
  }

  const decidedAt = Date.parse(approval.decidedAt);
  return Number.isFinite(decidedAt) &&
    new Date(decidedAt).toISOString() === approval.decidedAt &&
    decidedAt <= now.getTime();
}




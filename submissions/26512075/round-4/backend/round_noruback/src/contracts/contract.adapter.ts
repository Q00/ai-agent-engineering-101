import { createHash } from 'node:crypto';
import { canonicalizePaymentJson } from '../payment/payment-event-auth.js';


export const CONTRACT_SCHEMA = 'meshkit.transaction-contract/v1';

type JsonObject = Readonly<Record<string, unknown>>;

export interface ContractWrapper extends JsonObject {
    readonly body: JsonObject;
    readonly hash: string;
    readonly auth_tags: unknown;
}

export interface NegotiationAgreement {
    readonly agreementId: string;
    readonly agreedAt: string;
    readonly contractId: string;
    readonly buyer: string;
    readonly seller: string;
    readonly amount: number;
    readonly currency: string;
}

export type ContractAgreementProjection = Pick<
    NegotiationAgreement,
    'agreementId' | 'agreedAt' | 'buyer' | 'currency'

>;

export interface ContractAuthenticator {
    verify(wrapper: ContractWrapper): boolean;
    projectAgreement(wrapper: ContractWrapper): ContractAgreementProjection;
}

export interface VerifiedContract {
    readonly contractId: string;
    readonly contractHash: string;
    readonly buyer: string;
    readonly seller: string;
    readonly amount: bigint;
    readonly currency: string;
    readonly wrapper: ContractWrapper;
}

export function requireJsonObject(value: unknown, error: string): JsonObject {
    if (typeof value !== 'object' || value === null || Array.isArray(value)) {
        throw new Error(error);
    }
    return value as JsonObject;
}


export function requireContractText(value: unknown, error: string): string {
    if (typeof value !== 'string' || value.trim().length === 0) {
        throw new Error(error);
    }
    return value;
}

function requireContractAmount(value: unknown, error: string): number {
    if (typeof value !== 'number' || !Number.isSafeInteger(value) || value <= 0) {
        throw new Error(error);
    }
    return value;
}

export function parseNegotiationAgreement(value: unknown): NegotiationAgreement {
    const err = 'INVALID_NEGOTIATION_AGREEMENT';
    const agreement = requireJsonObject(value, err);
    const agreedAt = requireContractText(agreement.agreedAt, err);
    if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/.test(agreedAt)) {
        throw new Error(err)
    }
    const timestamp = new Date(agreedAt);
    if (!Number.isFinite(timestamp.getTime())) {
        throw new Error(err);
    }
    const normAgreedAt = agreedAt.includes('.') ? agreedAt : agreedAt.replace('Z', '.000Z');
    if (timestamp.toISOString() !== normAgreedAt) {
        throw new Error(err)
    }

    return {
        agreementId: requireContractText(agreement.agreementId, err),
        agreedAt,
        contractId: requireContractText(agreement.contractId, err),
        buyer: requireContractText(agreement.buyer, err),
        seller: requireContractText(agreement.seller, err),
        amount: requireContractAmount(agreement.amount, err),
        currency: requireContractText(agreement.currency, err),
    };
}

export function hashContractBody(body: JsonObject): string {
    return createHash('sha256').update(canonicalizePaymentJson(body), 'utf8').digest('hex');
}

export class ContractAdapter {
    constructor(private readonly authenticator: ContractAuthenticator) {}

    verify(originalWrapper: unknown, originalAgreement: unknown): VerifiedContract {
        const agreement = parseNegotiationAgreement(originalAgreement);
        const err = 'INVALID_CONTRACT_WRAPPER';
        const wrapper = requireJsonObject(JSON.parse(canonicalizePaymentJson(originalWrapper)), err);
        const body = requireJsonObject(wrapper.body, err);
        const hash = requireContractText(wrapper.hash, err);
        if (!Object.hasOwn(wrapper, 'auth_tags') || wrapper.auth_tags === null) {
            throw new Error(err);
        }
        if (body.schema !== CONTRACT_SCHEMA) {
            throw new Error('UNSUPPORTED_CONTRACT_SCHEMA');
        }
        if (hashContractBody(body) !== hash) {
            throw new Error('CONTRACT_HASH_MISMATCH');
        }

        const signedWrapper = wrapper as ContractWrapper;

        if (this.authenticator.verify(signedWrapper) !== true) {
            throw new Error('CONTRACT_AUTHENTICATION_FAILED');
        }

        const offer = requireJsonObject(body.offer, err);
        const parties = requireJsonObject(body.parties, err);
        const contractId = requireContractText(body.contract_id, err);
        const seller = requireContractText(parties.seller, err);
        const amount = requireContractAmount(offer.total, err);
        const { agreementId, agreedAt, buyer, currency } = this.authenticator.projectAgreement(signedWrapper);

        if (
            agreement.agreementId !== agreementId || agreement.agreedAt !== agreedAt ||
            agreement.contractId !== contractId || agreement.buyer !== buyer || agreement.seller !== seller ||
            agreement.amount !== amount || agreement.currency !== currency
        ) {
            throw new Error('CONTRACT_AGREEMENT_MISMATCH');
        }

        return { contractId, contractHash: hash, buyer, seller, amount: BigInt(amount), currency, wrapper: signedWrapper };
    }
}




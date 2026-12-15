import { createHmac, timingSafeEqual } from 'node:crypto';
import {
  CONTRACT_SCHEMA,
  hashContractBody,
  parseNegotiationAgreement,
  requireContractText,
  requireJsonObject,
  type ContractAgreementProjection,
  type ContractAuthenticator,
  type ContractWrapper,
  type NegotiationAgreement,
} from './contract.adapter.js';

export type SyntheticContractKeys = Readonly<Record<string, string>>;

type PartyRole = 'buyer' | 'seller';

const INVALID_FIXTURE = 'INVALID_SYNTHETIC_CONTRACT';

function tag(hash: string, role: PartyRole, key: string): string {
  return createHmac('sha256', key)
    .update(`week13.synthetic-contract/v1:${role}:${hash}`, 'utf8')
    .digest('hex');
}

function matchesTag(value: unknown, hash: string, role: PartyRole, key: string | undefined): boolean {
  if (!key || typeof value !== 'string' || !/^[a-f0-9]{64}$/.test(value)) {
    return false;
  }
  return timingSafeEqual(Buffer.from(value, 'hex'), Buffer.from(tag(hash, role, key), 'hex'));
}

export class SyntheticContractAuthenticator implements ContractAuthenticator {
  private readonly keys: ReadonlyMap<string, string>;

  constructor(keys: SyntheticContractKeys) {
    this.keys = new Map(Object.entries(keys));
  }

  verify(wrapper: ContractWrapper): boolean {
    if (typeof wrapper.auth_tags !== 'object' || wrapper.auth_tags === null || Array.isArray(wrapper.auth_tags)) {
      return false;
    }
    const tags = requireJsonObject(wrapper.auth_tags, INVALID_FIXTURE);
    const parties = requireJsonObject(wrapper.body.parties, INVALID_FIXTURE);
    const buyer = requireContractText(parties.buyer, INVALID_FIXTURE);
    const seller = requireContractText(parties.seller, INVALID_FIXTURE);
    return matchesTag(tags.buyer, wrapper.hash, 'buyer', this.keys.get(buyer)) &&
      matchesTag(tags.seller, wrapper.hash, 'seller', this.keys.get(seller));
  }

  projectAgreement(wrapper: ContractWrapper): ContractAgreementProjection {
    // These field locations are defined only by the synthetic fixture.
    const agreement = requireJsonObject(wrapper.body.agreement, INVALID_FIXTURE);
    const parties = requireJsonObject(wrapper.body.parties, INVALID_FIXTURE);
    const offer = requireJsonObject(wrapper.body.offer, INVALID_FIXTURE);
    return {
      agreementId: requireContractText(agreement.id, INVALID_FIXTURE),
      agreedAt: requireContractText(agreement.agreed_at, INVALID_FIXTURE),
      buyer: requireContractText(parties.buyer, INVALID_FIXTURE),
      currency: requireContractText(offer.currency, INVALID_FIXTURE),
    };
  }
}

export function signSyntheticContract(agreement: NegotiationAgreement, keys: SyntheticContractKeys): ContractWrapper {
  const { agreementId, agreedAt, contractId, buyer, seller, amount, currency } = parseNegotiationAgreement(agreement);
  const signingKeys = new Map(Object.entries(keys));
  const buyerKey = signingKeys.get(buyer);
  const sellerKey = signingKeys.get(seller);
  if (!buyerKey || !sellerKey) {
    throw new Error('MISSING_SYNTHETIC_CONTRACT_KEY');
  }

  const body = {
    schema: CONTRACT_SCHEMA,
    contract_id: contractId,
    offer: { total: amount, currency },
    parties: { buyer, seller },
    agreement: { id: agreementId, agreed_at: agreedAt },
  };
  const hash = hashContractBody(body);
  return {
    body,
    hash,
    auth_tags: { buyer: tag(hash, 'buyer', buyerKey), seller: tag(hash, 'seller', sellerKey) },
  };
}










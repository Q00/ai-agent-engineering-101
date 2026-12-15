import { Inject, Injectable, Module, type DynamicModule } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { ContractAdapter } from '../contracts/contract.adapter.js';
import { SyntheticContractAuthenticator } from '../contracts/synthetic-contract.fixture.js';
import { PaymentLedgerService, type PaymentLedgerSnapshot } from './ledger/payment-ledger.service.js';

import { PaymentModule } from './payment.module.js';
import { approvalMatches, routePayment, type PaymentApproval, type PaymentMandate } from './payment-mandate.js';

export interface CheckoutInput {
    agreement: unknown;
    wrapper: unknown;
    mandate: PaymentMandate;
    approval?: PaymentApproval;
}

interface MockPaymentReceipt {
    mode: 'simulation';
    status: 'paid';
    txnId: string;
}

export type CheckoutResult = 
    | { status: 'confirm'; route: 'confirm' }
    | { status: 'rejected'; route: 'confirm' | 'reject' }
    | { status: 'settled' | 'refunded'; route: 'auto' | 'confirm'; payment: MockPaymentReceipt; transaction: PaymentLedgerSnapshot };


@Injectable()
export class PaymentWorkflowService {
    constructor(
        @Inject(ContractAdapter) private readonly contracts: ContractAdapter,
        private readonly ledger: PaymentLedgerService,
    ) {}

    async checkout(input: CheckoutInput): Promise<CheckoutResult> {
        const contract = this.contracts.verify(input.wrapper, input.agreement);
        const route = routePayment(contract, input.mandate);

        if (route === 'reject') return { status: 'rejected', route };
        if (route === 'confirm') {
            if (input.approval?.decision === 'no') return { status: 'rejected', route };
            if (!approvalMatches(contract, input.mandate, input.approval)) return { status: 'confirm', route };
        }

        const payment = await this.ledger.recordPaid(contract);
        await this.ledger.settle(payment.txnId);
        const txn = await this.ledger.readTransaction(payment.txnId);
        return {
            status: txn.status === 'refunded' ? 'refunded': 'settled',
            route,
            payment: { mode: 'simulation', status: 'paid', txnId: payment.txnId },
            transaction: txn
        };
    }

    async refund(txnId: string): Promise<PaymentLedgerSnapshot> {
        await this.ledger.refund(txnId);
        return this.ledger.readTransaction(txnId);
    }

    readBalances() {
        return this.ledger.readBalances();
    }
}

@Module({})
export class PaymentWorkflowModule {
    static register(contractAdapter?: ContractAdapter): DynamicModule {
        return {
            module: PaymentWorkflowModule,
            imports: [PaymentModule],
            providers: [
                contractAdapter ? { provide: ContractAdapter, useValue: contractAdapter } : {
                    provide: ContractAdapter,
                    inject: [ConfigService],
                    useFactory: (config: ConfigService) => {
                        const raw = config.get<string>('PAYMENT_SIMULATION_KEYS');
                        let keys;
                        try {
                            keys = JSON.parse(raw ?? '{}');
                        } catch {
                            throw new Error('Invalid PAYMENT_SIMULATION_KEYS configuration');
                        }
                        if (!keys || typeof keys !== 'object' || Array.isArray(keys) ||
                            Object.values(keys).some(key => typeof key !== 'string' || !key.trim())) {
                            throw new Error('PAYMENT_SIMULATION_KEYS must map party names to signing keys');
                        }
                        return new ContractAdapter(new SyntheticContractAuthenticator(keys));
                    },
                },
                PaymentWorkflowService,
            ],
            exports: [PaymentWorkflowService, PaymentModule],
        };
    }
}

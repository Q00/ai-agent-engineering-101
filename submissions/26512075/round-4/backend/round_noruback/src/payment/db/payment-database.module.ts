import { Module } from '@nestjs/common';
import { createPaymentPool, PAYMENT_DB_POOL, PaymentPoolLifeCycle } from '../payment.service.js';

export { createPaymentPool, PAYMENT_DB_POOL, PaymentPoolLifeCycle, readPaymentDatabaseUrl } from '../payment.service.js';

@Module({
  providers: [
    { provide: PAYMENT_DB_POOL, useFactory: createPaymentPool },
    PaymentPoolLifeCycle
  ],
  exports: [PAYMENT_DB_POOL],
})
export class PaymentDatabaseModule {}

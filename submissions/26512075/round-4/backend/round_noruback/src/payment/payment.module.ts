import { Module } from '@nestjs/common';
import { PaymentDatabaseModule } from './db/payment-database.module.js';
import { PaymentLedgerService } from './ledger/payment-ledger.service.js';
import { PaymentEventConsumer } from './consumers/payment-event.consumer.js';
import { PaymentController } from './payment.controller.js';


@Module({
  imports: [PaymentDatabaseModule],
  controllers: [PaymentController],
  providers: [PaymentLedgerService, PaymentEventConsumer],
  exports: [PaymentDatabaseModule, PaymentLedgerService, PaymentEventConsumer],
})
export class PaymentModule {}

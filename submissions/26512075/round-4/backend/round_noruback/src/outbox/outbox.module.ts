import { Module } from '@nestjs/common';
import { OutboxService } from './outbox.service.js';
import { OutboxController } from './outbox.controller.js';
import { PaymentDatabaseModule } from '../payment/db/payment-database.module.js';

@Module({
  imports: [PaymentDatabaseModule],
  controllers: [OutboxController],
  providers: [OutboxService],
  exports: [OutboxService],
})
export class OutboxModule {}

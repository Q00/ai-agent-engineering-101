import { Controller, Get, ServiceUnavailableException } from '@nestjs/common';
import { PaymentKafkaWorker } from './payment-kafka.worker.js';

@Controller('kafka')
export class PaymentKafkaController {
  constructor(private readonly worker: PaymentKafkaWorker) {}

  @Get()
  readiness() {
    const state = this.worker.snapshot();
    if (state.status !== 'ready' && state.status !== 'disabled') {
      throw new ServiceUnavailableException(state);
    }
    return state;
  }
}

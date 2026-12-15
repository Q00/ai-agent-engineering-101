import { Controller, Get, Inject, ServiceUnavailableException } from '@nestjs/common';
import type { Pool } from 'pg';
import { PAYMENT_DB_POOL } from './payment.service.js';

@Controller('payment')
export class PaymentController {
  constructor(@Inject(PAYMENT_DB_POOL) private readonly pool: Pool) {}

  @Get()
  async readiness() {
    try {
      await this.pool.query('SELECT txn_id FROM public.payment_trades LIMIT 0');
      return { status: 'ready', database: 'payment_lab', mode: 'simulation' };
    } catch {
      throw new ServiceUnavailableException('Payment database unavailable');
    }
  }
}

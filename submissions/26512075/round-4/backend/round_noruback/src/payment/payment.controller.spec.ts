import { Test } from '@nestjs/testing';
import { PaymentController } from './payment.controller.js';
import { PaymentModule } from './payment.module.js';
import { PAYMENT_DB_POOL } from './payment.service.js';

describe('PaymentController', () => {
  it('loads the controller and closes the payment pool on shutdown', async () => {
    const pool = { end: vi.fn().mockResolvedValue(undefined) };
    const module = await Test.createTestingModule({ imports: [PaymentModule] })
      .overrideProvider(PAYMENT_DB_POOL)
      .useValue(pool)
      .compile();

    expect(module.get(PaymentController)).toBeInstanceOf(PaymentController);
    await module.close();
    expect(pool.end).toHaveBeenCalledOnce();
  });
});

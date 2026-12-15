import { createPaymentPool, readPaymentDatabaseUrl } from './payment.service.js';

const { query, end } = vi.hoisted(() => ({ query: vi.fn(), end: vi.fn() }));
vi.mock('pg', () => ({
  Pool: class {
    on = vi.fn();
    query = query;
    end = end;
  },
}));

describe('payment database pool', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.stubEnv('PAYMENT_DATABASE_URL', 'postgresql://localhost/payment_lab');
  });
  afterEach(() => vi.unstubAllEnvs());

  it.each([undefined, 'invalid', 'https://localhost/payment_lab', 'postgresql://localhost/round4'])(
    'rejects an invalid payment database URL (%s)',
    (value) => {
      vi.stubEnv('PAYMENT_DATABASE_URL', value);
      expect(readPaymentDatabaseUrl).toThrow('PAYMENT_DATABASE_URL');
    },
  );

  it('returns an open pool after verifying the connected database', async () => {
    query.mockResolvedValue({ rows: [{ database: 'payment_lab' }] });
    const pool = await createPaymentPool();
    expect(query).toHaveBeenCalledWith('SELECT current_database() AS database');
    expect(pool).toBeDefined();
    expect(end).not.toHaveBeenCalled();
  });

  it('closes the pool if the server reports a different database', async () => {
    query.mockResolvedValue({ rows: [{ database: 'round4' }] });
    await expect(createPaymentPool()).rejects.toThrow('payment_lab');
    expect(end).toHaveBeenCalledOnce();
  });

  it('closes the pool if the connection check fails', async () => {
    query.mockRejectedValue(new Error('connection failed'));
    await expect(createPaymentPool()).rejects.toThrow('payment_lab');
    expect(end).toHaveBeenCalledOnce();
  });
});

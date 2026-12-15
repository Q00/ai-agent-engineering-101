import { Inject, Injectable, Logger, type OnApplicationShutdown } from '@nestjs/common';
import { Pool } from 'pg';
 

export const PAYMENT_DB_POOL = Symbol('PAYMENT_DB_POOL');

const dbName = 'payment_lab';
const logger = new Logger('PaymentDatabaseModule');

export function readPaymentDatabaseUrl(): string {
    const connectionString = process.env.PAYMENT_DATABASE_URL?.trim();
    if (!connectionString) {
        throw new Error('PAYMENT_DATABASE_URL is required');
    }

    let url: URL;
    try {
        url = new URL(connectionString);
    } catch {
        throw new Error('PAYMENT_DATABASE_URL must be a Postgres URL');
    }

    if (!['postgres:', 'postgresql:'].includes(url.protocol) || !url.hostname) {
        throw new Error('PAYMENT_DATABASE_URL must be a Postgres URL with a host');
    } 
    if (url.pathname !== `/${dbName}`) {
        throw new Error('PAYMENT_DATABASE_URL must be a target payment_lab');
    }
    return connectionString;
}

export async function createPaymentPool(): Promise<Pool> {
    const connectionString = readPaymentDatabaseUrl();
    let pool: Pool;

    try {
        pool = new Pool({ connectionString, connectionTimeoutMillis: 5_000 });
    } catch {
        throw new Error('not configure the payment_lab PostgreSQL pool');
    }

    pool.on('error', () => logger.error('An idle payment_lab connection failed'));

    let actualDatabase: string | undefined;

    try {
        const { rows } = await pool.query<{ database: string }> (
            'SELECT current_database() AS database',
        );
        actualDatabase = rows[0]?.database;
    } catch {
        await pool.end();
        throw new Error('not connect to payment_lab PostgresSQL');
    }

    if (actualDatabase !== dbName) {
        await pool.end();
        throw new Error('Payment PostgresSQL connection did not resolve to payment_lab');
    }

    return pool;
}

@Injectable()
export class PaymentPoolLifeCycle implements OnApplicationShutdown {
    constructor(@Inject(PAYMENT_DB_POOL) private readonly pool: Pool) {}

    async onApplicationShutdown(): Promise<void> {
        await this.pool.end();
    }
}

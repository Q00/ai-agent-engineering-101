import { BadRequestException, Body, ConflictException, Controller, Get, HttpCode, NotFoundException, Post } from '@nestjs/common';
import { InjectDataSource } from '@nestjs/typeorm';
import { DataSource } from 'typeorm';
import { PaymentLedgerService, type ConfirmedMarketSettlement } from './ledger/payment-ledger.service.js';

const fields = 'market, chain::text, order_id, checkout_hash, sku, inventory_unit, quantity, amount::float8, shop_fee::float8, buyer_fee::float8';
type SettlementRow = ConfirmedMarketSettlement & { ledger_seq: string; delivered_at: Date | null; delivery_state: string };

@Controller('payment/market-settlements')
export class MarketSettlementsController {
  constructor(@InjectDataSource() private readonly inventory: DataSource, private readonly ledger: PaymentLedgerService) {}

  @Get()
  recent(): Promise<SettlementRow[]> {
    return this.inventory.query(`SELECT ${fields}, ledger_seq::text, delivered_at,
      CASE WHEN delivered_at IS NOT NULL THEN 'delivered'
           WHEN delivery_conflict IS NOT NULL THEN 'conflict' ELSE 'pending' END AS delivery_state
      FROM public.confirmed_market_settlements s ORDER BY s.ledger_seq DESC, market, chain, order_id LIMIT 100`);
  }

  @Post()
  @HttpCode(200)
  async deliver(@Body() body: Record<string, unknown> | null) {
    if (!body || typeof body.market !== 'string' || !body.market || typeof body.order_id !== 'string' || !body.order_id ||
        typeof body.chain !== 'string' || !/^[1-9][0-9]{0,18}$/.test(body.chain) || BigInt(body.chain) > 9223372036854775807n) {
      throw new BadRequestException('Expected market, chain and order_id');
    }
    const [order] = await this.inventory.query<ConfirmedMarketSettlement[]>(
      `SELECT ${fields} FROM public.confirmed_market_settlements WHERE (market,chain,order_id)=($1,$2,$3)`,
      [body.market, body.chain, body.order_id],
    );
    if (!order) throw new NotFoundException('Market settlement has not been confirmed');
    if (Object.entries(order).some(([key, value]) => body[key] !== value)) {
      throw new ConflictException('Delivery does not match the confirmed market settlement');
    }
    const event = await this.ledger.recordMarketSettlement(order);
    return { market: order.market, chain: order.chain, order_id: order.order_id, checkout_hash: order.checkout_hash,
      txn_id: event.payload.contract_id, event_id: event.eventId };
  }
}

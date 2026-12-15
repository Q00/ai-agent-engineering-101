import { Controller, Get, ServiceUnavailableException } from '@nestjs/common';
import { DataSource } from 'typeorm';

@Controller('database')
export class DatabaseController {
  constructor(private readonly inventory: DataSource) {}

  @Get()
  async readiness() {
    try {
      await this.inventory.query('SELECT sku FROM public.inventory LIMIT 0');
      return { status: 'ready', database: 'inventory' };
    } catch {
      throw new ServiceUnavailableException('Inventory database unavailable');
    }
  }
}

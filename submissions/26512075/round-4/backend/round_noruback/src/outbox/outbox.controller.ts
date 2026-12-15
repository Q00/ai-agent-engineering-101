import { Controller, Get, Param, ParseUUIDPipe } from '@nestjs/common';
import { OutboxService } from './outbox.service.js';

@Controller('outbox')
export class OutboxController {
  constructor(private readonly outboxService: OutboxService) {}

  @Get()
  findAll() {
    return this.outboxService.findAll();
  }

  @Get(':id')
  findOne(@Param('id', new ParseUUIDPipe()) id: string) {
    return this.outboxService.findOne(id);
  }
}

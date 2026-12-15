import { Test, TestingModule } from '@nestjs/testing';
import { OutboxController } from './outbox.controller.js';
import { OutboxService } from './outbox.service.js';

describe('OutboxController', () => {
  let controller: OutboxController;

  beforeEach(async () => {
    const module: TestingModule = await Test.createTestingModule({
      controllers: [OutboxController],
      providers: [{ provide: OutboxService, useValue: {} }],
    }).compile();

    controller = module.get<OutboxController>(OutboxController);
  });

  it('should be defined', () => {
    expect(controller).toBeDefined();
  });
});

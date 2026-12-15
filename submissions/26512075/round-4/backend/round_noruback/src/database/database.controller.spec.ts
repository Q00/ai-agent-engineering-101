import { Test, TestingModule } from '@nestjs/testing';
import { DataSource } from 'typeorm';
import { DatabaseController } from './database.controller.js';

describe('DatabaseController', () => {
  let controller: DatabaseController;

  beforeEach(async () => {
    const module: TestingModule = await Test.createTestingModule({
      controllers: [DatabaseController],
      providers: [{ provide: DataSource, useValue: { query: vi.fn().mockResolvedValue([]) } }],
    }).compile();

    controller = module.get<DatabaseController>(DatabaseController);
  });

  it('reports readiness with empty inventory', async () => {
    await expect(controller.readiness()).resolves.toEqual({ status: 'ready', database: 'inventory' });
  });
});

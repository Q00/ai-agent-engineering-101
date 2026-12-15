import { Test } from '@nestjs/testing';
import { DatabaseService } from './database.service.js';


import { getRepositoryToken } from '@nestjs/typeorm';
import { Inventory } from './entities/inventory.entity.js';

describe('DatabaseService', () => {

  const registeredInventory: Inventory = {
    sku: 'TEST-SKU-001',
    unitCost: '10000000000',
    stock: 3,
    askUnitPrice: '10000000000',
  };

  const findOneBy = vi.fn();
  let service: DatabaseService;

  beforeEach(async () => {
    findOneBy.mockReset().mockImplementation(
    async ({ sku }: { sku: string }): Promise<Inventory | null> => 
      sku === registeredInventory.sku ? registeredInventory : null,
    );

    const moduleRef = await Test.createTestingModule({
      providers: [
        DatabaseService,
        {
          provide: getRepositoryToken(Inventory),
          useValue: { findOneBy },
        },
      ],
    }).compile();

    service = moduleRef.get(DatabaseService);
  });
  
  

  it('creates the service', () => {
    expect(service).toBeDefined();
  });

  it('returns inventory for a registred SKU', async() => {
    const sku = registeredInventory.sku;

    
    await expect(service.findInventoryBySku(sku)).resolves.toEqual(
      registeredInventory,
    );
    expect(findOneBy).toHaveBeenCalledWith({ sku });
  });

  it('returns null to an unregistered SKU', async () => {
    const sku = 'TEST_SKU_MISSING';

    await expect(service.findInventoryBySku(sku)).resolves.toBeNull();
    expect(findOneBy).toHaveBeenCalledWith({ sku });
  });
});

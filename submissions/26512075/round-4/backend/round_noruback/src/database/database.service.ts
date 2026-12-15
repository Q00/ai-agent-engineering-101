import { Injectable } from '@nestjs/common';
//import { CreateDatabaseDto } from './dto/create-database.dto.js';
//import { UpdateDatabaseDto } from './dto/update-database.dto.js';

import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm'; 
import { Inventory } from './entities/inventory.entity.js';

@Injectable()
export class DatabaseService {
    constructor(
        @InjectRepository(Inventory)
        private readonly inventoryRepository: Repository<Inventory>,
    ) {}


    findInventoryBySku(sku: string): Promise<Inventory | null> {
        return this.inventoryRepository.findOneBy({ sku });
    }
}

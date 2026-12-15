import { Module } from '@nestjs/common';
import { DatabaseService } from './database.service.js';
import { DatabaseController } from './database.controller.js';

import { DatabaseCheckService } from './database-check.service.js';

import { TypeOrmModule } from '@nestjs/typeorm';
import { Inventory } from './entities/inventory.entity.js';


@Module({
  imports: [TypeOrmModule.forFeature([Inventory])],
  controllers: [DatabaseController],
  providers: [DatabaseService, DatabaseCheckService],
  exports: [DatabaseService, DatabaseCheckService],
})

export class DatabaseModule {}

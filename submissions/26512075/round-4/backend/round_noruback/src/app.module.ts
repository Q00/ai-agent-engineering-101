import { Module } from '@nestjs/common';
import { createObserveModule } from '@nestjs/observe';
import { AppController } from './app.controller.js';
import { MarketSettlementsController } from './payment/market-settlements.controller.js';
import { AppService } from './app.service.js';

import { ConfigModule, ConfigService } from '@nestjs/config';
import { TypeOrmModule } from '@nestjs/typeorm';
import { DatabaseModule } from './database/database.module.js';
import { PaymentWorkflowModule } from './payment/payment-workflow.service.js';
import { PaymentKafkaController } from './payment/payment-kafka.controller.js';
import { PaymentKafkaWorker } from './payment/payment-kafka.worker.js';
import { OutboxModule } from './outbox/outbox.module.js';

export const { ObserveModule, ObserveInstrument } = createObserveModule();

@Module({
  imports: [
    ConfigModule.forRoot({
      isGlobal: true,
      envFilePath: ['.env', '../.env', '../.env.payment'],
    }),
    ObserveModule.forRootAsync({
      inject: [ConfigService],
      useFactory: (config: ConfigService) => {
        const appKey = config.get<string>('OBSERVE_APP_KEY');
        const appSecret = config.get<string>('OBSERVE_APP_SECRET');
        return { enabled: Boolean(appKey && appSecret), appKey, appSecret, serviceId: 'round_noruback' };
      },
    }),
    TypeOrmModule.forRootAsync({
      inject: [ConfigService],
      useFactory: (config: ConfigService) => {
        const password = config.get<string>('DB_PASSWORD');

        if(!password) {
          throw new Error('DB_PASSWORD is required');
        }

        return {
          type: 'postgres',
          host: config.get<string>('DB_HOST') ?? '127.0.0.1',
          port: Number(config.get<string>('DB_PORT') ?? 5433),
          username: config.get<string>('DB_USERNAME') ?? 'round4',
          password,
          database: config.get<string>('DB_DATABASE') ?? 'round4',
          autoLoadEntities: true,
          synchronize: false,
        }
      }
    }),
    DatabaseModule,
    PaymentWorkflowModule.register(),
    OutboxModule,
  ],
  controllers: [AppController, MarketSettlementsController, PaymentKafkaController],
  providers: [AppService, PaymentKafkaWorker],
})
export class AppModule {}

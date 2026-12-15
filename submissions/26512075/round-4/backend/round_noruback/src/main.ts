import { NestFactory } from '@nestjs/core';
import { AppModule, ObserveInstrument } from './app.module.js';

async function bootstrap() {
  const app = await NestFactory.create(AppModule, {
    instrument: ObserveInstrument,
  });
  app.enableShutdownHooks();
  const port = process.env.PORT ?? 3000;
  if (process.env.NEST_BIND_ADDRESS) {
    await app.listen(port, process.env.NEST_BIND_ADDRESS);
  } else {
    await app.listen(port);
  }
}
await bootstrap();

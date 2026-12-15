import { writeFile } from 'node:fs/promises';
import { NestFactory } from '@nestjs/core';
import { Kafka } from 'kafkajs';
import { AppModule } from '../../dist/app.module.js';

const brokers = process.env.KAFKA_BROKERS;
const admin = brokers ? new Kafka({ brokers: brokers.split(',') }).admin() : undefined;
const topic = process.env.PAYMENT_KAFKA_TOPIC;
let app;
let created = false;
try {
  if (admin) {
    await admin.connect();
    created = await admin.createTopics({ topics: [{ topic, numPartitions: 1, replicationFactor: 1 }] });
    if (!created) throw new Error('Test topic already exists');
  }
  app = await NestFactory.create(AppModule, { abortOnError: false, logger: false });
  await app.listen(0, '127.0.0.1');
  const stopped = new Promise(resolve => process.once('SIGTERM', resolve));
  await writeFile(process.argv[2], await app.getUrl());
  await stopped;
} finally {
  await app?.close();
  if (created) {
    try { await admin.deleteGroups([process.env.PAYMENT_KAFKA_GROUP]); }
    finally { await admin.deleteTopics({ topics: [topic] }); }
  }
  await admin?.disconnect();
}

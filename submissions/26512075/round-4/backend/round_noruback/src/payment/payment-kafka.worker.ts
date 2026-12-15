import { Injectable, Logger, type BeforeApplicationShutdown, type OnApplicationBootstrap } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { Kafka, Partitioners, type Consumer, type Producer } from 'kafkajs';
import timers from 'node:timers/promises';
import { OUTBOX_PUBLISH_TIMEOUT_MS } from '../outbox/outbox-publisher.js';
import { OutboxService } from '../outbox/outbox.service.js';
import { PaymentEventConsumer } from './consumers/payment-event.consumer.js';
import { deliver } from './payment-delivery.js';

type WorkerStatus = 'disabled' | 'connecting' | 'ready' | 'reconnecting' | 'stopped';

function pause(ms: number, signal: AbortSignal) {
  return timers.setTimeout(ms, undefined, { signal }).catch((error: unknown) => {
    if (!signal.aborted) throw error;
  });
}

@Injectable()
export class PaymentKafkaWorker implements OnApplicationBootstrap, BeforeApplicationShutdown {
  private readonly logger = new Logger(PaymentKafkaWorker.name);
  private running?: Promise<void>;
  private readonly shutdown = new AbortController();

  private status: WorkerStatus = 'disabled';
  private retryDelayMs = 0;

  snapshot() {
    return { status: this.status, retryDelayMs: this.retryDelayMs };
  }

  constructor(
    private readonly config: ConfigService,
    private readonly outbox: OutboxService,
    private readonly events: PaymentEventConsumer,
  ) {}

  onApplicationBootstrap(): void {
    if (this.running || this.shutdown.signal.aborted) return;
    const brokers = this.config
      .get<string>('KAFKA_BROKERS')
      ?.split(',')
      .map((b) => b.trim())
      .filter(Boolean);
    if (!brokers?.length) return;
    const topic = this.config.get<string>('PAYMENT_KAFKA_TOPIC') ?? 'payment-events';
    const groupId = this.config.get<string>('PAYMENT_KAFKA_GROUP') ?? 'payment-aggregates';
    this.running = this.run(brokers, topic, groupId);
  }

  private async run(brokers: string[], topic: string, groupId: string): Promise<void> {
    const signal = this.shutdown.signal;
    while (!signal.aborted) {
      this.status = 'connecting';
      try {
        await this.runCycle(brokers, topic, groupId);
      } catch (error) {
        if (!signal.aborted) {
          this.logger.warn(`Kafka connection failed (${error instanceof Error ? error.name : 'unknown'})`);
        }
      }
      if (signal.aborted) break;
      this.retryDelayMs = Math.min(30_000, this.retryDelayMs * 2 || 1_000);
      this.status = 'reconnecting';
      this.logger.warn(`Retrying Kafka in ${this.retryDelayMs} ms; settlement API remains available`);
      await pause(this.retryDelayMs, signal);
    }
  }

  private async runCycle(brokers: string[], topic: string, groupId: string): Promise<void> {
    const cycle = new AbortController();
    const signal = AbortSignal.any([cycle.signal, this.shutdown.signal]);
    const stop = () => {
      if (signal.aborted) return;
      this.status = 'reconnecting';
      cycle.abort();
    };
    let producer: Producer | undefined;
    let consumer: Consumer | undefined;
    try {
      const kafka = new Kafka({
        clientId: 'round-noruback',
        brokers,
        requestTimeout: OUTBOX_PUBLISH_TIMEOUT_MS,
        retry: { retries: 2 },
      });
      producer = kafka.producer({
        createPartitioner: Partitioners.DefaultPartitioner,
        retry: { retries: 0 },
      });
      // Only the outer loop may restart the pair, after both clients disconnect.
      consumer = kafka.consumer({ groupId, retry: { retries: 2, restartOnFailure: async () => false } });
      consumer.on(consumer.events.CRASH, stop);
      consumer.on(consumer.events.DISCONNECT, stop);
      producer.on(producer.events.DISCONNECT, stop);
      producer.on(producer.events.REQUEST_TIMEOUT, stop);

      await producer.connect();
      if (signal.aborted) return;
      await consumer.connect();
      if (signal.aborted) return;
      await consumer.subscribe({ topics: [topic], fromBeginning: true });
      if (signal.aborted) return;
      await this.startConsumption(consumer, groupId, signal);
      // KafkaJS can resolve run() after reporting a failed group join via CRASH.
      if (signal.aborted) return;
      this.retryDelayMs = 0;
      this.status = 'ready';
      this.logger.log(`Payment worker started for topic ${topic} and group ${groupId}`);
      const connected = producer;
      await this.outbox.publishUntilStopped(
        {
          publish: async (message) => {
            signal.throwIfAborted();
            try {
              await connected.send({
                topic,
                acks: -1,
                timeout: OUTBOX_PUBLISH_TIMEOUT_MS,
                messages: [{ key: message.payload.contract_id, value: JSON.stringify(message) }],
              });
            } catch (error) {
              // Let the publisher persist the failed attempt before disposing the clients.
              stop();
              throw error;
            }
          },
        },
        signal,
      );
    } finally {
      stop();
      await Promise.allSettled([consumer?.disconnect(), producer?.disconnect()]);
    }
  }

  private startConsumption(consumer: Consumer, groupId: string, signal: AbortSignal): Promise<void> {
    return consumer.run({
      autoCommit: false,
      eachBatchAutoResolve: false,
      eachBatch: async (context) => {
        const { batch } = context;
        const active = () => !signal.aborted && context.isRunning() && !context.isStale();
        for (const message of batch.messages) {
          try {
            const done = await deliver(
              {
                group: groupId,
                topic: batch.topic,
                partition: batch.partition,
                offset: message.offset,
                value: message.value,
              },
              {
                active,
                heartbeat: () => context.heartbeat(),
                sleep: (ms) => pause(ms, signal),
                consume: (group, value) => this.events.consume(group, value),
                quarantine: async (record, reason, attempts) => {
                  await this.events.quarantine(record, reason, attempts);
                  this.logger.warn(
                    `Quarantined ${batch.topic}/${batch.partition}/${message.offset}: ${reason}`,
                  );
                },
                commit: (offset) =>
                  consumer.commitOffsets([{ topic: batch.topic, partition: batch.partition, offset }]),
              },
            );
            if (!done || !active()) return;
            context.resolveOffset(message.offset);
          } catch {
            this.logger.error(
              `Payment event failed at ${batch.topic}/${batch.partition}/${message.offset}; retrying`,
            );
            await pause(1000, signal);
            if (active()) await context.heartbeat();
            return;
          }
        }
      },
    });
  }

  async beforeApplicationShutdown(): Promise<void> {
    this.shutdown.abort();
    await this.running;
    this.retryDelayMs = 0;
    this.status = 'stopped';
  }
}

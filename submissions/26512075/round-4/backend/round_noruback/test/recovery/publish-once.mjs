import { spawnSync } from 'node:child_process';
import assert from 'node:assert/strict';
import { Pool } from 'pg';
import { OutboxPublisher } from '../../dist/outbox/outbox-publisher.js';

const pool = new Pool();
const broker = {
  async publish(message) {
    const result = spawnSync('docker', ['exec', '-i', process.env.RECOVERY_KAFKA_CONTAINER,
      '/opt/kafka/bin/kafka-console-producer.sh', '--bootstrap-server', 'localhost:9092',
      '--topic', 'payment-recovery', '--sync', '--producer-property', 'acks=all'],
    { input: JSON.stringify(message) + '\n', encoding: 'utf8', timeout: 45000 });
    if (result.error) throw result.error;
    assert.equal(result.status, 0, result.stderr);
    // The synchronous producer has received the broker ACK. The DB update is still pending.
    if (process.argv[2] === 'crash-after-ack') process.kill(process.pid, 'SIGKILL');
  },
};
try {
  assert.equal(await new OutboxPublisher(pool, broker).publishNext(), true);
} finally {
  await pool.end();
}

// Private stdin from the seller host, after it authenticates the buyer's action.
import { readFileSync } from 'node:fs';
import { SendMessage } from './send-message.ts';

const { request, seller, decision, services } = JSON.parse(readFileSync(0, 'utf8'));
const response = await SendMessage(request, seller, async () => decision, services);
process.stdout.write(JSON.stringify(response));

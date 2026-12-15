import { handle, type Intent, type Offer, type Ports } from './adapter.ts';

import { grantPorts, type GrantContext } from './grant-ports.mts';

type Message = {
  messageId: string;
  parts: ReadonlyArray<{ text?: string }>;
  taskId?: string;
  metadata?: { from?: string };
};

interface Decision {
  intent: Intent;
  replyText?: string;
  confirmedOffer?: Offer;
}

// The seller resolves these from its request context and offer store.
// Neither message metadata nor model output can supply the buyer or the offer.
interface SellerContext {
  taskId: string;
  authenticatedBuyer: string | null;
  // Version bound to this authenticated request, independent of the latest offer.
  actionVersion?: string;
  offer?: Offer;
  route: 'jwt' | 'receipt';
}

export async function SendMessage(
  request: { id: unknown; params: { message: Message } },
  seller: SellerContext,
  decide: (message: Message) => Promise<Decision>,
  services: Ports | GrantContext,
) {
  const message = request.params.message;
  if (!message.messageId?.trim() || (message.taskId !== undefined && message.taskId !== seller.taskId)) {
    throw new Error('Message does not match the active task');
  }
  const decision = await decide(message);
  return handle('issueAtomic' in services ? services : grantPorts(services), {
    id: request.id, taskId: seller.taskId, messageId: message.messageId,
    principal: seller.authenticatedBuyer, offer: seller.offer, route: seller.route,
    intent: decision.intent, actionVersion: seller.actionVersion, confirmedOffer: decision.confirmedOffer,
    replyText: decision.replyText, now: Date.now(),
  });
}

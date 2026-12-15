export type Offer = { taskId:string; item:string; price:number; version:string; unit:string; expiresAt:number };
export type Intent = 'inquiry'|'bargain'|'confirm'|'cancel'|'change_item'|'unknown';
export type Artifact = {checkout_jwt:string} | {receipt:Record<string,unknown>};
export interface Ports {
  // Must atomically validate current offer, inventory, existing margin and authorization,
  // reserve stock, and issue or reuse a signed artifact by idempotency key.
  issueAtomic(offer:Offer, principal:string, messageId:string, route:'jwt'|'receipt'):Promise<Artifact | null>;
  // Must invalidate outstanding grants for this authenticated conversation.
  revoke(taskId:string, principal:string, version:string):Promise<boolean>;
  // Verify signature with existing auth module, expiry, current grant, item, price and principal.
  verify(artifact:Artifact, offer:Offer, principal:string, sessionId?:string):Promise<boolean>;
}
export function response(id:unknown, taskId:string, text:string, artifact?:Artifact, preserveCheckout = false) {
  return {jsonrpc:'2.0',id,result:{id:taskId,status:{state:'TASK_STATE_INPUT_REQUIRED',message:{messageId:crypto.randomUUID(),role:'ROLE_AGENT',parts:[{text}]}},artifacts: preserveCheckout ? [] : [{artifactId:crypto.randomUUID(),parts:[{data:artifact??{kind:'no_checkout'}}]}]}};
}
export async function handle(p:Ports, x:{id:unknown;taskId:string;principal:string|null;messageId:string;intent:Intent;actionVersion?:string;replyText?:string;offer?:Offer;confirmedOffer?:Offer;route:'jwt'|'receipt';now:number}) {
  const reply=(text:string,a?:Artifact)=>response(x.id,x.taskId,text,a);
  const conversation = (text: string) => response(x.id, x.taskId, text, undefined, true);
  if (x.intent === 'inquiry' || x.intent === 'bargain' || x.intent === 'unknown') {
    return conversation(x.replyText?.trim() || '상품과 가격을 확인해 주세요.');
  }
  if (!x.principal?.trim()) return reply('구매 권한을 확인해 주세요.');
  if (x.intent === 'cancel' || x.intent === 'change_item') {
    if (!x.actionVersion?.trim() || (x.offer && x.actionVersion !== x.offer.version)) {
      return conversation('취소할 제안의 버전을 다시 확인해 주세요.');
    }
    try {
      if (!await p.revoke(x.taskId, x.principal, x.actionVersion)) {
        return conversation('해당 버전의 제안을 확인할 수 없습니다.');
      }
    } catch {
      return conversation('이전 결제서 취소를 확인하지 못했습니다. 같은 대화에서 다시 요청해 주세요.');
    }
    return reply(x.intent === 'cancel' ? '구매 요청을 취소했습니다.' : '이전 제안을 취소했습니다. 새 상품과 가격을 확인해 주세요.');
  }
  if (x.intent !== 'confirm') return conversation('상품과 가격을 확인해 주세요.');
  const o = x.offer;
  const confirmed = x.confirmedOffer;
  if (!o || !confirmed || o.taskId !== x.taskId || !o.version?.trim() || !o.item?.trim() || !o.unit?.trim()
      || !Number.isSafeInteger(o.price) || o.price <= 0 || !Number.isSafeInteger(o.expiresAt) || o.expiresAt <= x.now
      || confirmed.taskId !== o.taskId || confirmed.version !== o.version || confirmed.item !== o.item
      || confirmed.price !== o.price || confirmed.unit !== o.unit || confirmed.expiresAt !== o.expiresAt) {
    return reply('상품과 가격을 다시 확인해 주세요.');
  }
  const a=await p.issueAtomic(o,x.principal,x.messageId,x.route);
  if (!a) return reply('결제 조건을 다시 확인해 주세요.');
  if (!shape(a,x.route,o)) {
    await p.revoke(x.taskId,x.principal,o.version);
    return reply('결제서를 발급할 수 없습니다.');
  }
  if (!await p.verify(a,o,x.principal)) {
    if (x.route === 'receipt') await p.revoke(x.taskId,x.principal,o.version);
    return conversation('결제서의 현재 상태를 확인할 수 없습니다.');
  }
  return reply(`${o.item} 한 개, ${o.price} credits입니다.`,a);
}
export function shape(a:unknown, route:'jwt'|'receipt', o:Offer):a is Artifact {
  if(!a||typeof a!=='object'||Array.isArray(a))return false;
  const x=a as Record<string,unknown>;
  if(route==='jwt')return Object.keys(x).length===1&&typeof x.checkout_jwt==='string'&&/^[\w-]+\.[\w-]+\.[\w-]+$/.test(x.checkout_jwt);
  const r=x.receipt as Record<string,unknown>|undefined;
  return Object.keys(x).length===1&&!!r&&typeof r==='object'&&r.item===o.item&&r.price===o.price&&typeof r.sig_seller==='string'&&r.sig_seller.length>0;
}
// ACP response must also be verified against the original receipt/offer, not merely signed.
export async function verifyAcp(p:Ports, status:number, body:unknown, o:Offer, principal:string){
  if(![200,201].includes(status)||!body||typeof body!=='object')return false;
  const b=body as Record<string,unknown>; const a={checkout_jwt:b.checkout_jwt};
  return typeof b.id==='string'&&b.id.length>0&&shape(a,'jwt',o)&&await p.verify(a,o,principal,b.id);
}

import { createHmac, timingSafeEqual } from 'node:crypto';
import { types } from 'node:util';


export const MAX_PAYMENT_JSON_DEPTH = 20;
export const MAX_PAYMENT_JSON_VALUES = 20_000;
export const MAX_PAYMENT_JSON_BYTES = 256 * 1024;

const depthError = `Payment JSON exceeds max container depth (${MAX_PAYMENT_JSON_DEPTH})`;
const valueError = `Payment JSON exceeds max value count (${MAX_PAYMENT_JSON_VALUES})`;
const bytesError = `Payment JSON exceeds max canonical UTF-8 bytes (${MAX_PAYMENT_JSON_BYTES})`;
const unsupportedError = 'Unsupported JSON value in payment record';

function compareCodePoints(left: string, right: string): number {
    let aa = 0;
    let bb = 0;
    while (aa < left.length && bb < right.length) {
        const leftPoint = left.codePointAt(aa)!;
        const rightPoint = right.codePointAt(bb)!;
        const diff = leftPoint - rightPoint;
        if (diff) return diff;
        const size = leftPoint > 0xffff ? 2: 1;
        aa += size;
        bb += size;
    }
    return (left.length - aa) - (right.length - bb);
}

export function canonicalizePaymentJson(value: unknown): string {

    const parts: string[] = [];
    const ancestors = new Set<object>();
    let bytes = 0;
    let values = 0;

    function append(part: string, size = Buffer.byteLength(part, 'utf-8')): void {
        if (bytes + size > MAX_PAYMENT_JSON_BYTES) throw new Error(bytesError);
        bytes += size;
        parts.push(part);
    }

    function appendString(input: string): void {
        const remain = MAX_PAYMENT_JSON_BYTES - bytes;
        if (input.length + 2 > remain) throw new Error(bytesError);
        if (/[\ud800-\udfff]/u.test(input)) throw new Error('Payment JSON contains a lone UTF-16 surrogate');


        let size = Buffer.byteLength(input, 'utf-8') + 2;
        if (size > remain) throw new Error(bytesError);
        // JSON escaping must account for every ASCII control character.
        // oxlint-disable-next-line no-control-regex
        for (const [char] of input.matchAll(/[\u0000-\u001f"\\]/g)) {
            size += '"\\\b\t\n\f\r'.includes(char) ? 1 : 5;
            if (size > remain) throw new Error(bytesError);
        }
        append(JSON.stringify(input), size);
    }

    function writeArray(input: unknown[], depth: number): void {
    if (input.length > MAX_PAYMENT_JSON_VALUES - values) throw new Error(valueError);
    append('[');
    for (let index = 0; index < input.length; index++) {
      const field = Object.getOwnPropertyDescriptor(input, index);
      if (!field || !('value' in field)) throw new Error(unsupportedError);
      if (index > 0) append(',');
      write(field.value, depth);
    }
    append(']');
  }

  function writeObject(input: object, depth: number): void {
    const fields: Array<{ key: string; value: unknown }> = [];
    let minimumKeyBytes = 0;
    for (const key in input) {
      const field = Object.getOwnPropertyDescriptor(input, key);
      if (!field?.enumerable) continue;
      if (!('value' in field)) throw new Error(unsupportedError);
      if (fields.length >= MAX_PAYMENT_JSON_VALUES - values) throw new Error(valueError);
      minimumKeyBytes += key.length + 3;
      if (bytes + minimumKeyBytes > MAX_PAYMENT_JSON_BYTES) throw new Error(bytesError);
      fields.push({ key, value: field.value });
    }
    fields.sort((a, b) => compareCodePoints(a.key, b.key));
    append('{');
    fields.forEach((field, index) => {
      if (index > 0) append(',');
      appendString(field.key);
      append(':');
      write(field.value, depth);
    });
    append('}');
  }

  function write(input: unknown, depth: number): void {
    if (++values > MAX_PAYMENT_JSON_VALUES) throw new Error(valueError);
    if (typeof input === 'string') {
      appendString(input);
      return;
    }
    if (input === null || typeof input === 'boolean') {
      append(JSON.stringify(input));
      return;
    }
    if (typeof input === 'number') {
      if (!Number.isFinite(input) || (Number.isInteger(input) && !Number.isSafeInteger(input))) {
        throw new Error('Unsupported JSON number in payment record');
      }
      if (input !== 0 && Math.abs(input) < 1e-4) {
        append(input.toExponential().replace(/e([+-])(\d)$/, (_match, sign, digit) => `e${sign}0${digit}`));
      } else {
        append(JSON.stringify(input));
      }
      return;
    }
    if (typeof input !== 'object' || types.isProxy(input)) throw new Error(unsupportedError);
    if (depth >= MAX_PAYMENT_JSON_DEPTH) throw new Error(depthError);
    if (ancestors.has(input)) throw new Error('Payment JSON contains a cycle');
    ancestors.add(input);
    const prototype = Object.getPrototypeOf(input);
    if (Array.isArray(input)) {
      if (prototype !== Array.prototype) throw new Error(unsupportedError);
      writeArray(input, depth + 1);
    } else {
      if (prototype !== Object.prototype && prototype !== null) throw new Error(unsupportedError);
      writeObject(input, depth + 1);
    }
    ancestors.delete(input);
  }

  write(value, 0);
  return parts.join('');
}

export function signPaymentEvent(payload: unknown, secret: string): string {
    if (typeof secret !== 'string' || secret.trim().length === 0) throw new Error('Payment HNAC secret is required');
    
    const canonical = canonicalizePaymentJson(payload);
    return createHmac('sha256', secret).update(canonical, 'utf8').digest('hex');
}

export function isPaymentAuthTag(value: unknown): value is string {
    return typeof value === 'string' && value.length === 64 && /^[a-f0-9]{64}$/.test(value);
}

export function verifyPaymentEvent(payload: unknown, authTag: string, secret: string): boolean {
    if (!isPaymentAuthTag(authTag)) return false;
    try { return timingSafeEqual(Buffer.from(signPaymentEvent(payload, secret), 'hex'), Buffer.from(authTag, 'hex'));     
    } catch {
        return false;
    }
}

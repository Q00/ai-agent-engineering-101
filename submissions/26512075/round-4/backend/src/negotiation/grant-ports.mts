import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import type { Artifact, Ports } from './adapter.ts';

// Provided by the trusted seller host for this call, never from an A2A message.
export interface GrantContext {
  contextId: string;
  kit: {
    name: string;
    market: string;
    tokens: { shop: string };
    shop_url: string;
    addresses: { shop: string };
    signer?: string;
    cap?: string;
  };
}

export function grantPorts(context: GrantContext): Ports {
  function call<T>(method: string, args: unknown[]): Promise<T> {
    const script = fileURLToPath(new URL('./checkout_service.py', import.meta.url));
    return new Promise((resolve, reject) => {
      const child = execFile(process.env.R4_PYTHON ?? 'python3', ['-B', script], { timeout: 20000 },
        (error, stdout) => {
          if (error) return reject(new Error('Negotiation grant service unavailable', { cause: error.code }));
          try { resolve(JSON.parse(stdout) as T); } catch { reject(new Error('Invalid grant service response')); }
        });
      child.stdin?.on('error', reject);
      child.stdin?.end(JSON.stringify({ ...context, method, args }));
    });
  }
  return {
    issueAtomic: (...args) => call<Artifact | null>('issue', args),
    verify: (...args) => call<boolean>('verify', args),
    revoke: (...args) => call<boolean>('revoke', args),
  };
}

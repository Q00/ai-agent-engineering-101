(function (root) {
  function ordered(value) {
    if (Array.isArray(value)) return value.map(ordered);
    if (value && typeof value === "object") {
      return Object.fromEntries(Object.keys(value).sort().map(key => [key, ordered(value[key])]));
    }
    return value;
  }
  const encoder = new TextEncoder();
  const canonical = value => encoder.encode(JSON.stringify(ordered(value)));
  const hex = bytes => Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, "0")).join("");
  const cryptoApi = root.crypto || require("node:crypto").webcrypto;
  async function digest(value) {
    return hex(await cryptoApi.subtle.digest("SHA-256", canonical(value)));
  }
  async function sign(key, value) {
    const secret = await cryptoApi.subtle.importKey("raw", encoder.encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    return hex(await cryptoApi.subtle.sign("HMAC", secret, canonical(value)));
  }
  async function makeContract(input) {
    const a = input.agreement;
    const body = {
      schema: "meshkit.transaction-contract/v1",
      contract_id: "ctr-" + (await digest(a)).slice(0, 16),
      parties: a.parties,
      item: a.item,
      offer: { unit_price: a.unit_price, qty: a.qty, total: a.total, currency: a.currency, fee_rate: a.fee_rate, fee: a.fee },
      terms: { warranty_hours: input.warranty_hours },
      negotiation_hash: await digest(input.messages),
      created_at: input.created_at
    };
    return { body, hash: await digest(body), auth_tags: {
      buyer: await sign("meshkit-demo-buyer-key", body),
      seller: await sign("meshkit-demo-seller-key", body)
    }};
  }
  const api = { makeContract, canonical };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.week13Contract = api;
})(globalThis);

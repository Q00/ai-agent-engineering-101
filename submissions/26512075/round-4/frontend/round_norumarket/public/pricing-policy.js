/*
 * Round 4  mini app pricing policy tool.
 * 
 *
 * Load /miniapp.js before this file.
 * Browser policy lookup. Checkout validation runs in the seller tool before signing.
 */

(() => {
  if (!window.miniapp || typeof window.miniapp.offer !== "function") {
    console.error(
      "[pricing_policy] Load /miniapp.js before this file."
    );
    return;
  }

  const description =
    "Returns the target profit margins and unresolved conditions " +
    "for the selling strategy. No arguments are required. " +
    "This tool provides policy information; it does not verify " +
    "the counterparty or enforce trade prices.";

  function getPricingPolicy() {
    return {
      currency: "credits",

      // Profit margins are calculated against the purchase cost.
      rate_basis: "purchase_cost",

      customer: {
        minimum_profit_bps: 1100,
        note:
          "Target profit is at least 11% of the purchase cost " +
          "for customer persona transactions. Verify the customer " +
          "type and any applicable fees."
      },

      agent: {
        minimum_profit_bps: 1180,
        note:
          "Target profit is at least 11.8% of the purchase cost " +
          "after seller transaction fees for agent-to-agent transactions."
      },

      fee_status:
        "Verify the live market fees and rounding rules before pricing.",

      identity_status:
        "claimed_from is unverified. Do not infer the counterparty type " +
        "from the claimed name or message alone.",

      unknown_identity:
        "Defer the final price until the counterparty type is verified. " +
        "Check whether the customer checkout flow can cause this " +
        "condition to block a transaction.",

      default_alpha_bps: 2000,
      alpha_step_bps: 50,
      quote_policy:
        "Use the verified market reference for the same SKU and quantity. Hold if missing or invalid. " +
        "Round up reference × (1 + alpha) to whole credits. Raise alpha by one step until " +
        "the quote strictly exceeds the floor. Return the first qualifying alpha and price.",
      experiments: {
        adjustments_bps: [500, -250],
        basis: "rounded_standard_opening_price",
        rounding: "ceil",
        eligibility: "candidate must strictly exceed the floor",
        automatic: false
      },
      accept_threshold_bps: 9800,
      max_counters: 2,
      counteroffer_policy:
        "Require verified buyer type, valid stock, SKU, quantity and terms. Never accept below floor. " +
        "Accept the buyer price at or above floor if it reaches 98% of the latest seller quote " +
        "or two counters have been issued. Otherwise, while counters remain, counter at the higher " +
        "of the floor and the rounded-up midpoint. A duplicate request replays its saved reply.",

      enforcement:
        "The seller host issues checkouts through the authenticated negotiation grant service. " +
        "Reject below-floor prices and hold when buyer type, inventory cost or seller fees are unverified."
    };
  }

  window.miniapp
    .offer("pricing_policy", description, getPricingPolicy)
    .then((response) => {
      if (!response.ok) {
        throw new Error(
          `Tool registration failed: HTTP ${response.status}`
        );
      }

      console.info(
        "[pricing_policy] app_pricing_policy registered."
      );
    })
    .catch((error) => {
      console.error("[pricing_policy]", error);
    });
})();
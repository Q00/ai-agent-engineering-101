# Final Recorder Summary

## recorder.jsonl
- Total attempts: 2
- Discarded attempts: 0/2
- Human interventions: 1
- Total elapsed seconds: 11.441

- Attempt 1: {"ts": 1795758894.6008096, "attempt": "console mock trade", "iteration_seconds": 0.011, "outcome": "adopted", "human_intervention": null}
- Attempt 2: {"ts": 1795759387.6925006, "attempt": "console mock trade", "iteration_seconds": 11.43, "outcome": "adopted", "human_intervention": {"ts": 1795759387.6803827, "reason": "routing requires confirmation", "approved": true, "input": "y"}}

## miniapp_recorder.jsonl
- Total attempts: 15
- Discarded attempts: 0/15
- Human interventions: 0
- Total elapsed seconds: 0.040

- Attempt 1: {"ts": 1795759016.174401, "attempt": "/negotiate", "iteration_seconds": 0.006, "outcome": "adopted", "human_intervention": null}
- Attempt 2: {"ts": 1795759019.9485304, "attempt": "/pay", "iteration_seconds": 0.003, "outcome": "adopted", "human_intervention": null}
- Attempt 3: {"ts": 1795759021.1876175, "attempt": "/refund", "iteration_seconds": 0.002, "outcome": "adopted", "human_intervention": null}
- Attempt 4: {"ts": 1795759121.0014849, "attempt": "/negotiate", "iteration_seconds": 0.002, "outcome": "adopted", "human_intervention": null}
- Attempt 5: {"ts": 1795759149.597774, "attempt": "/pay", "iteration_seconds": 0.003, "outcome": "adopted", "human_intervention": null}
- Attempt 6: {"ts": 1795759179.1116743, "attempt": "/refund", "iteration_seconds": 0.001, "outcome": "adopted", "human_intervention": null}
- Attempt 7: {"ts": 1795766957.6450472, "attempt": "/negotiate", "iteration_seconds": 0.002, "outcome": "adopted", "human_intervention": null}
- Attempt 8: {"ts": 1795766961.1645591, "attempt": "/pay", "iteration_seconds": 0.003, "outcome": "adopted", "human_intervention": null}
- Attempt 9: {"ts": 1795766963.4995167, "attempt": "/refund", "iteration_seconds": 0.002, "outcome": "adopted", "human_intervention": null}
- Attempt 10: {"ts": 1795766978.0603464, "attempt": "/negotiate", "iteration_seconds": 0.003, "outcome": "adopted", "human_intervention": null}
- Attempt 11: {"ts": 1795766997.6604705, "attempt": "/pay", "iteration_seconds": 0.003, "outcome": "adopted", "human_intervention": null}
- Attempt 12: {"ts": 1795767008.467512, "attempt": "/refund", "iteration_seconds": 0.002, "outcome": "adopted", "human_intervention": null}
- Attempt 13: {"ts": 1795768237.7913904, "attempt": "/negotiate", "iteration_seconds": 0.003, "outcome": "adopted", "human_intervention": null}
- Attempt 14: {"ts": 1795768283.8708339, "attempt": "/pay", "iteration_seconds": 0.003, "outcome": "adopted", "human_intervention": null}
- Attempt 15: {"ts": 1795768296.4133186, "attempt": "/refund", "iteration_seconds": 0.002, "outcome": "adopted", "human_intervention": null}

## Verified results
- Automated tests: 20/20 PASS.
- Console replay: 2/2 PASS.
- Mini app replay: 5/5 PASS.

## Limitations
- Original W7/W11 contract compatibility remains unverified.
- Round 4 integration is interface-level only.
- Mock negotiation uses deterministic demo agents.
- Recorder metrics cover recorded runtime attempts, not the entire development process.
- Live blockchain payment was not attempted for Week 13.
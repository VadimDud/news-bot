# LSTM Live Readiness

Status: **not approved for live trading**. No orders are authorized.

- [ ] Complete frozen prospective evaluation; resolve the 5-minute revision
  incident under an explicit policy without deleting STOP or rewriting history.
- [ ] Build a timestamp-aligned prediction/stock/futures input with immutable
  source and model provenance. Never substitute stock prices for futures.
- [ ] Add a versioned full-bar forward probability ledger and bind its hash to
  the evaluation manifest; current prospective evaluation deliberately does
  not provide one.
- [ ] Verify contract identity, RUB price multiplier, lot size, actual broker
  costs, margin schedule and expiry against instrument metadata.
- [ ] Add pooled cash accounting, stock lots, intratrade mark-to-market,
  variation margin, margin calls and explicit roll handling.
- [ ] Record clean commit, exact command, dependencies, input fingerprints,
  time window and enrollment linkage in every confirmatory manifest.
- [ ] Pass an independent forward paper period with frozen gates and baselines.
- [ ] Test sandbox partial/rejected fills, restart recovery, reconciliation,
  idempotent orders, stale data, loss limits and emergency shutdown.
- [ ] Obtain explicit manual live approval after all gates pass.

Limitations: the simulator currently measures independent fixed-unit diagnostic
legs with static initial margin, not executable portfolio returns. Unit tests
do not establish profitability or satisfy any live approval gate.

Next step: implement the provenance-validated prediction/futures-price join.

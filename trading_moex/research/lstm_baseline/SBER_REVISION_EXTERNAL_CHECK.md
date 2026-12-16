# Independent volume check: inconclusive (2026-11-23)

Public MOEX ISS requests for SBER minute candles on board TQBR failed at
transport level. A second client (`curl`) reported a TLS unexpected EOF for
both requests. No exchange response or minute bars were obtained. This is
not evidence of zero volume, a market closure, a gap, or either row version.

Endpoint: `https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/securities/SBER/candles.json`.
Query: `interval=1`, `iss.meta=off`, with the following Moscow `from` / `till`:

| from | till | Comparison using sandbox-native volume units |
|---|---|---|
| 2026-11-17 15:15:00 | 2026-11-17 15:29:59 | Sum of three original 5min bars 187209; after revision 173541. Sandbox 15min: 187209. |
| 2026-11-21 02:45:00 | 2026-11-21 02:59:59 | Single 15min bar: 200 vs 202. |

For the first window also compare 15:25:00 through 15:29:59 separately
(29179 vs 15511) so offsets elsewhere in the 15min sum cannot hide a mismatch.
The sandbox collector stores the supplied volume without conversion. Before
comparing totals, verify the instrument, applicable board and trading session,
minute timestamp convention, both feeds' volume units and the lot size in
effect on that date if needed. Do not assume the overnight sandbox bar
corresponds to a TQBR session. Do not fill missing minutes with zeros without
supporting exchange evidence. Preserve the original exchange response and
its retrieval time if available. Agreement would support a version, not
prove why the sandbox changed it or authorize a study restart.

## Broker follow-up: 2026-11-23

Read-only T-Bank Sandbox `market_data.get_candles`, instrument UID
`e6123145-9665-43e0-8413-cd61b8aa9b13`. Minute queries started at
09:15:20 UTC; direct 5min/15min queries at 09:15:38 UTC. Intervals below
are half-open, UTC. Volumes are API-native counts with no conversion. All
returned rows listed here had `is_complete=true`.

- Nov 17 12:15-12:30: all 15 consecutive minutes returned. Volumes grouped
  by five minutes: [23918,13464,10193,18805,15202],
  [43161,9007,3687,15235,5358], [2403,2573,8692,2094,13417]. Last five
  sum to 29179, matching the direct 5min response and the first archived
  volume, not the conflicting 15511. Full sum 187209 matches direct 15min.
- Nov 20 23:45 to Nov 21 00:00: returned minute:volume pairs were
  48:23, 51:6, 52:122, 54:2, 55:5, 57:41, 58:1, 59:2. These eight rows
  sum to 202; direct 15min also returned 202, matching the revised volume,
  not the original 200. Seven minute timestamps were absent, not imputed.

These observations establish present broker-feed consistency for volume,
not historical availability, a reason for revision, or independent exchange
confirmation. No new study run or evaluation. Next decision: review the
archive-only collection policy independently of the frozen study STOPs.

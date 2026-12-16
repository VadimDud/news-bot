# SBER 15min sandbox revision: volume only

The affected forward candle began at `2026-11-20 23:45:00` UTC
(`2026-11-21 02:45:00` Moscow). Its scheduled end was 00:00 UTC.
Evidence below is from retained `candles.json` and `status.json` under
`artifacts/runs/lstm_automation/<run-id>/`. Times in run IDs are worker start
times, not exchange publication times.

| Observation | Run ID | Open | High | Low | Close | Volume |
|---|---|---:|---:|---:|---:|---:|
| First retained batch containing the bar | `20261121T005536264596Z` | 288.22 | 288.68 | 287.77 | 288.63 | 200 |
| Last matching batch | `20261121T211236253813Z` | 288.22 | 288.68 | 287.77 | 288.63 | 200 |
| First conflicting batch; STOP | `20261121T221336263338Z` | 288.22 | 288.68 | 287.77 | 288.63 | 202 |

All 21 retained observations before the conflict agree. The first run started
55 minutes after scheduled close; the conflict was observed in a run starting
over 22 hours after close. Only volume changed for this bar (+2, +1%). The
collector filters for completed intervals and the API completion flag, but its
normalized rows do not retain that flag or the upstream revision timestamp.
These batches establish a discrepancy, not its cause or the correct volume.

A read-only SQLite lookup in `sber_research_20261117T091017677811Z/research.db`
for SBER/15min and that exact begin timestamp matches the first row above.
Last successful count: 342 of 2,000 forward bars. Do not overwrite the row,
remove STOP, or count the rejected batch toward evaluation. Unlike the 5min
incident this is forward data, not frozen training history.

Next step: review a prospective policy for retaining timestamped versions
separately from the immutable study input before authorizing any restart.

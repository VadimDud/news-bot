# SBER candle revisions: proposed policy v1

Status: for review; not a restart or deployment authorization. Applies to
SBER sandbox 5min and 15min separately. A changed volume counts as a revision
even if all prices match. There is no magnitude threshold or automatic winner.

## Source priority

Use T-Bank first: it is the user's execution broker. For these studies the
recorded feed is T-Bank Sandbox market data, not a record of live fills.
Use MOEX ISS only as an optional independent comparison, not a required
input, fallback for missing bars, or replacement for broker observations.
Source priority does not select between two versions returned by T-Bank.

## Observation while a study is stopped

Keep collection separate from study admission. A future archive-only job may
call the existing read-only market-data collector, **not** the study worker.
Give it write access only to a new observation archive, never to the study DB,
enrollment directory, STOP or evaluation claims. No orders or model calls.

Store every successful normalized batch under a new run ID; never overwrite
an earlier batch. Record source, instrument, period, requested interval,
collection start/end (UTC), collector version and SHA-256 of the rows. Store
failures separately; a failed or empty request is not evidence of a deletion.
Key comparisons by source, instrument, period and UTC candle start. Compare
all OHLCV fields on overlap; retain both versions and their observation times.
Do not equate receipt time with publication time. For old batches only worker
start time is available as a proxy. Absence outside overlap proves nothing.

## Study admission

On conflict preserve the last accepted inputs, reject the conflicting batch,
record the changed fields and notify once per new incident. Do not count
archive rows as forward progress, pick a version by subsequent performance,
or backfill the pause. For the current 5min frozen-history and 15min forward
incidents, keep both STOP files. Any decision to retire or resume either
study must cite its enrollment, incident evidence, treatment of the gap and
compatibility with the original protocol. An incompatible change requires a
new study with a new future boundary, not a rewritten enrollment.

## Evidence check (2026-11-23)

Offline comparison of all retained batches containing each disputed row:

| Period | Candle start (UTC) | Observations before / at conflict | Difference |
|---|---|---:|---|
| 15min | 2026-11-20 23:45 | 21 / 1 | Volume 200 to 202 |
| 5min | 2026-11-17 12:25 | 10 / 1 | Open, low and volume changed |

For each of the 33 batches the SHA-256 of compact JSON-serialized `rows`
matched both `candles.json.source_sha256` and the corresponding `status.json`
hash. This establishes local consistency, not source authenticity or which
version is correct. Details: `SBER_15MIN_REVISION_INCIDENT.md` and
`SBER_5MIN_REVISION_INCIDENT.md`.

Next decision: approve or reject an archive-only observer independent of both
stopped studies. Its activation does not approve a study restart.

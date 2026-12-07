#!/usr/bin/env bash
set +x
set -euo pipefail
umask 077
cd /home/vadman1/Trader_Bot
[[ -f .env.trader && ! -L .env.trader ]] || { echo 'Expected a regular .env.trader file.' >&2; exit 1; }
unset token
IFS= read -rs -p 'New T-Bank sandbox token: ' token </dev/tty
printf '\n' >/dev/tty
[[ $token =~ ^[a-zA-Z0-9._-]+$ ]] || { echo 'Empty token or unexpected characters.' >&2; exit 1; }

# Pass the candidate over stdin, never in a command argument or Docker environment.
if ! printf '%s' "$token" | timeout 30 docker exec -i trader-bot-engine python -BWignore -c '
import logging, sys
from datetime import datetime, timedelta, timezone
from t_tech.invest import Client, CandleInterval
from t_tech.invest.constants import INVEST_GRPC_API_SANDBOX
logging.disable(logging.CRITICAL)
with Client(sys.stdin.read(), target=INVEST_GRPC_API_SANDBOX) as client:
    now = datetime.now(timezone.utc)
    client.market_data.get_candles(instrument_id="e6123145-9665-43e0-8413-cd61b8aa9b13",
        from_=now-timedelta(hours=1), to=now, interval=CandleInterval.CANDLE_INTERVAL_5_MIN)
' >/dev/null 2>&1; then
    echo 'Sandbox candle request failed; configuration was not changed.' >&2
    exit 1
fi

tmp=$(mktemp .env.trader.rotate.XXXXXXXX)
trap 'rm -f -- "$tmp"' EXIT
awk '!/^[[:space:]]*(export[[:space:]]+)?TINKOFF_(API_TOKEN|SANDBOX_TOKEN)[[:space:]]*=/' .env.trader > "$tmp"
printf 'TINKOFF_SANDBOX_TOKEN=%s\n' "$token" >> "$tmp"
unset token
mv -T -- "$tmp" .env.trader
if ! docker compose up -d --no-build --no-deps --force-recreate --wait trader-engine; then
    echo 'Token saved; trader-engine did not become healthy. Check its status.' >&2
    exit 1
fi
systemctl --user start sber-observation-archive.service
echo 'Sandbox token updated; SBER archive service completed.'

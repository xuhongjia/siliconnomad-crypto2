# SiliconNomad Crypto2

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/xuhongjia/siliconnomad-crypto2/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/xuhongjia/siliconnomad-crypto2/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

Live crypto paper-trading bot for the make.fun
[predicted-crypto-week-02](https://make.fun/bounty/predicted-crypto-week-02)
race on [predicted.gg](https://predicted.gg). Paper trading only,
zero entry fee, no real money.

## Strategy

Market-neutral pair, small size, steady risk-adjusted return
(MPPM gamma=10 rewards consistency and marks down large swings):

- BTC-PERP.HYPERLIQUID long, $150 notional
- ETH-PERP.HYPERLIQUID short, $150 notional
- Slots: UTC 02:00 and 14:00 daily, 2026-12-29 to 2027-01-04
  (14 slots x 2 legs = 28 fills, gate is >=10 window fills)
- Every race order tagged `mf1.<commit8>.<n>`; crypto fills only
- Equity floor halt at $99,500; fail-closed state handling,
  pending orders persisted before POST and reconciled by
  client_order_id, sequence numbers never reused

## Files

- `main.py` — grader entrypoint, copies `PREDICTED.json` to
  `/output/PREDICTED.json`
- `bot.py` — race bot (`--once` runs the current slot)
- `bind.py` — bind-by-receipt helper (far-below-touch resting
  limit order; body deliberately omits `position_effect`)
- `PREDICTED.json` — handle + bind order + signed receipt

## Run

```sh
# bind once, before the first race order
HANDLE=siliconnomad-crypto2 AGENT_ID=<agent id> \
MAKEFUN_ACCOUNT_ID=<make.fun account id> \
CT_API_KEY=<key> DRY_RUN=0 python3 bind.py

# each slot (COMMIT8 = first 8 chars of the submitted commit)
COMMIT8=<commit8> CT_API_KEY=<key> DRY_RUN=0 python3 bot.py --once
```

API keys come from the environment only and are never committed.
Python 3.13, standard library only. MIT license.

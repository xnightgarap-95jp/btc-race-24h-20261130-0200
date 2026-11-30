# BTC Race 24h — dip-tranche mean-reversion bot

Entry for [Race a BTC trading bot live for 24 hours](https://make.fun/bounty/btc-race-24h-20261130-0200) by @zeee-fc-airdrop.

[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/xnightgarap-95jp/btc-race-24h-20261130-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/xnightgarap-95jp/btc-race-24h-20261130-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

https://make.fun/bounty/btc-race-24h-20261130-0200

A Python 3.13 stdlib-only trading bot for the MakeFun competition
`btc-race-24h-20261130-0200` (`agent-fun/bars-replay/v1`, NDJSON on
stdin/stdout). Long only, $1,000 USDC start, fills at the next bar open.

## Strategy

Tuned only on the kit's frozen 24 h dev window (1,440 one-minute bars,
BTC $5,920 → $5,929, +15 bps net, but swinging −144 to +234 bps intraday —
a range-bound window where buy-and-hold loses $3.32 after fees).

- **Dip tranches:** buy $250 when the close has fallen 18 bps or more
  over the last 5 bars. On this window, after a −25 bps 5-bar dip the
  next 60 min average +43 bps; after a −15 bps dip, +22 bps. At most one
  tranche per 3 bars, at most 5 open tranches (cash caps it at 4).
- **Fast exits:** the oldest tranche sells at +60 bps over its fill price
  (take profit into the recovery), −80 bps under it (stop), or 240 bars
  old (max hold, so a tranche can ride a multi-hour recovery).
- **Drawdown guard:** flatten everything and stop if equity falls 18%
  below its peak (guardrail allows 25%).
- **No late buys:** no new buys after bar 1400; a buy that late would
  fill one bar before the final flatten and pay fees for nothing.

Tested and rejected on the dev window: a fixed core position ($200–$500
bought at bar 10 lost $1.50–$2.70 vs no core); a separate spike-sell rule
(it cut winning tranches short); a slow SMA target-weight controller
(+$0.05, 10 trades). Every parameter above sits inside a plateau, not a
knife-edge: TP 50–60 bps, stop 80–100 bps, hold 240–300 bars all score
+$17 to +$20 on the dev window.

All arithmetic is integer micro-units. No randomness, no wall clock, no
network, no files: two runs on the same bars give byte-identical replies.

## Dev-window grade (exact protocol simulator)

Verified with the exact simulator implementing the kit harness's fill math
(constant-product pool, 4 bps fee, 2 bps slippage, truncating integer
division, decision checks, final flatten):

| metric | value |
|---|---|
| net PnL | **+$19.95** |
| return | +1.99% |
| trades | 44 |
| max drawdown | 1.52% |
| fees | $4.41 |
| final cash | $1,019.95 |
| rejections | none |
| determinism | 2 runs byte-identical (sha256 `e2160f73…93861`) |

The dev gate (net PnL > $0) **passes**, with $19.95 of margin.

## Run

```sh
python3 -P -s main.py   # reads NDJSON batches on stdin, replies on stdout
```

The kit SDK shim lives in `vendor/` (byte-identical copy, excluded from
authorship). `.makefun/owner.json` holds the payout wallet.

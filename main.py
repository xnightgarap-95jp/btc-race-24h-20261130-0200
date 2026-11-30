"""BTC race bot: dip-tranche mean reversion on 1-minute cbBTC bars.

Protocol: agent-fun/bars-replay/v1 (NDJSON hello / batch / done on stdin,
one reply per batch on stdout). Long only, $1,000 USDC start, fills at the
next bar open. Python 3.13 standard library only, integer arithmetic only,
no clock, no network, no files: the same bars give byte-identical replies.

Strategy, tuned only on this competition's frozen 24 h dev window:
  - Buy a $250 tranche when the close has fallen 18 bps or more over the
    last 5 bars (a sharp dip partly reverts over the next hours on this
    window), at most one tranche per 3 bars and at most 5 open tranches.
  - Exit the oldest tranche when it is 60 bps over its fill price
    (take profit into the recovery), 80 bps under it (stop), or 240 bars
    old (max hold). Exits are checked before any new buy each batch.
  - Drawdown guard: if equity falls 18% below its peak, flatten the whole
    position and stop trading (guardrail allows 25%).
  - No new buys after bar 1400: a buy that late would fill one bar before
    the final flatten and pay fees for nothing.
A fixed core position was tested on the dev window and rejected: buying
$200-$500 at bar 10 lost about $1.50-$2.70 versus no core, so the bot
holds cash until a dip signal arrives. A separate spike-sell rule was
also tested and rejected: it cut winning tranches short.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
BPS = 10_000
TRANCHE = 250_000_000        # $250 per dip buy, in micro-USDC
DIP_BPS = 18                 # 5-bar fall that triggers a buy
DIP_LAG = 5                  # bars over which the fall is measured
BUY_COOLDOWN = 3             # minimum bars between buys
MAX_TRANCHES = 5             # maximum open tranches at once
TAKE_PROFIT_BPS = 60         # sell a tranche this far above its fill price
STOP_BPS = 80                # sell a tranche this far below its fill price
MAX_HOLD_BARS = 240          # sell a tranche this old whatever its price
NO_BUY_AFTER = 1400          # last bar on which a buy may be decided
DRAW_DOWN_BPS = 1800         # flatten and stop at this equity drawdown
MAX_SLIPPAGE_BPS = 100       # 1% past the close the order was decided on


class Bot:
    def __init__(self):
        self.closes = []      # close per bar, micro-USDC price units
        self.tranches = []    # [qty, fill_price, fill_bar] oldest first
        self.last_buy_bar = -10 ** 9
        self.peak_equity = 1_000_000_000
        self.stopped = False

    def _apply_fills(self, batch):
        for fill in batch.get("fills", []):
            if fill.get("status") != "filled" or fill.get("symbol") != SYMBOL:
                continue
            qty = int(fill["qty"])
            if qty <= 0:
                continue
            if fill.get("side") == "buy":
                self.tranches.append([qty, int(fill["price"]), batch["seq"]])
            else:
                left = qty
                while left > 0 and self.tranches:
                    take = left if left < self.tranches[0][0] else self.tranches[0][0]
                    self.tranches[0][0] -= take
                    left -= take
                    if self.tranches[0][0] == 0:
                        self.tranches.pop(0)

    def on_batch(self, state, batch):
        self._apply_fills(batch)
        close = state.close(SYMBOL)
        if close is None or state.warming_up:
            return []
        self.closes.append(close)
        if state.equity > self.peak_equity:
            self.peak_equity = state.equity
        if self.stopped:
            return []
        if state.equity * BPS < self.peak_equity * (BPS - DRAW_DOWN_BPS):
            self.stopped = True
            held = state.positions.get(SYMBOL)
            if held is not None and held.qty > 0:
                return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []
        # Exit the oldest tranche first: take-profit, stop, or max hold.
        if self.tranches:
            qty, fill_price, fill_bar = self.tranches[0]
            gain_bps = (close - fill_price) * BPS // fill_price
            if (gain_bps >= TAKE_PROFIT_BPS or gain_bps <= -STOP_BPS
                    or state.seq - fill_bar >= MAX_HOLD_BARS):
                return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        # Buy a dip tranche.
        if (len(self.closes) > DIP_LAG and state.seq <= NO_BUY_AFTER
                and state.seq - self.last_buy_bar >= BUY_COOLDOWN
                and len(self.tranches) < MAX_TRANCHES and state.cash >= TRANCHE):
            fall_bps = (close - self.closes[-1 - DIP_LAG]) * BPS // self.closes[-1 - DIP_LAG]
            if fall_bps <= -DIP_BPS:
                self.last_buy_bar = state.seq
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": TRANCHE,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []


BOT = Bot()
makefun_bars.run(BOT.on_batch)

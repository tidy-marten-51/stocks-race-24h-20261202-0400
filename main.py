"""Tiered session-breakout bot for stocks-race-24h-20261202-0400.

Trades NVDAX, QQQX, SPYX and TSLAX on 1-minute bars with $1,000 paper,
long only. The idea: tokenized stocks barely move overnight and do their
real moving around the US session, so the bot only enters during the
morning-to-afternoon stretch (07:00-16:59 UTC), rides breakouts with a
trailing stop, banks half the position at a profit target, and flattens
everything at 17:00 UTC instead of giving the day back overnight.

Entries, per asset, in tiers (one position per asset at a time):
  probe   - the close makes a new PROBE_BARS-bar high and sits above its
            120-bar average: buy 12.5% of equity.
  confirm - the close makes a new CONFIRM_BARS-bar high, flat or while a
            probe is held: buy 25% of equity (or top a probe up to 25%).
  dip     - NVDAX / TSLAX only: the close sits at least DIP_BPS below its
            60-bar high and has started to bounce (close above the previous
            close): buy 12.5% of equity.

Exits, per asset, checked on every fresh bar while held:
  take-profit - at +TAKE_PROFIT_BPS over cost, sell half the position.
  trailing    - the position's value falls TRAIL_BPS below its peak value
                since entry: sell everything.
  session-end - from 17:00 UTC: sell everything, and no new entries until
                the next morning (entry hours end at 16:59 UTC).

All math is exact integer math on the raw price units the protocol sends
(no floats, no wall clock, no randomness), so the two graded executions
produce identical action logs. Orders cap their slippage at 100 bps past
the latest close. A round trip costs about 42 bps, so every entry needs a
real move: the probe needs a fresh high plus a rising average, the dip
needs a 150 bp washout plus a bounce.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

# Lookbacks, in bars (1-minute bars).
CONFIRM_BARS = 180
PROBE_BARS = 90
SMA_BARS = 120
DIP_BARS = 60

# Dip entry: bps below the trailing DIP_BARS-bar high.
DIP_BPS = 150
# Only the two volatile assets dip-buy; QQQX/SPYX moves are too small
# to clear the ~42 bp round-trip cost.
DIP_SYMBOLS = ("NVDAX", "TSLAX")

# Position sizes, in bps of equity.
PROBE_BPS_OF_EQUITY = 1250
FULL_BPS_OF_EQUITY = 2500

# Exits, in bps of the position's value against its cost.
TRAIL_BPS = 100
TAKE_PROFIT_BPS = 250

# Trading hours, UTC, read off the bar time of each batch.
ENTRY_HOUR_LO = 7
ENTRY_HOUR_HI = 16
SESSION_END_HOUR = 17

MAX_SLIPPAGE_BPS = 100
# Value over cost, scaled by 1,000,000 (so 1,000,000 is breakeven).
RATIO_SCALE = 1_000_000

# Stage of a held position: 1 = probe/dip size, 2 = full size.
STAGE_PROBE = 1
STAGE_FULL = 2


class Series:
    """One asset's closes and position bookkeeping."""

    def __init__(self):
        self.closes = []
        self.peak_ratio = 0
        self.stage = 0


SERIES = {}


def series(symbol):
    s = SERIES.get(symbol)
    if s is None:
        s = Series()
        SERIES[symbol] = s
    return s


def trailing_high(closes, bars):
    """The highest of the `bars` closes before the latest one."""
    return max(closes[-bars - 1:-1])


def on_batch(state, batch):
    if state.warming_up:
        for bar in batch["bars"]:
            series(bar["symbol"]).closes.append(int(bar["c"]))
        return []

    fresh = set()
    for bar in batch["bars"]:
        fresh.add(bar["symbol"])
        series(bar["symbol"]).closes.append(int(bar["c"]))

    hour = (state.t // 3_600_000) % 24
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    orders = []
    cash_left = state.cash

    for info in state.hello["symbols"]:
        symbol = info["symbol"]
        if symbol not in fresh:
            continue
        s = series(symbol)
        closes = s.closes
        close = closes[-1]
        held = state.positions.get(symbol)

        if held is not None:
            value = state.value(symbol, held.qty)
            ratio = value * RATIO_SCALE // held.cost if held.cost > 0 else 0
            if ratio > s.peak_ratio:
                s.peak_ratio = ratio

            if hour >= SESSION_END_HOUR:
                orders.append({"side": "sell", "symbol": symbol, "qty": held.qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
                s.peak_ratio = 0
                s.stage = 0
                continue

            if s.stage == STAGE_FULL and ratio >= RATIO_SCALE + TAKE_PROFIT_BPS * 100:
                half = held.qty // 2
                if half > 0 and state.value(symbol, half) >= min_notional:
                    orders.append({"side": "sell", "symbol": symbol, "qty": half,
                                   "max_slippage_bps": MAX_SLIPPAGE_BPS})
                    s.stage = STAGE_PROBE
                    continue

            if s.peak_ratio > 0 and ratio * 10_000 <= s.peak_ratio * (10_000 - TRAIL_BPS):
                orders.append({"side": "sell", "symbol": symbol, "qty": held.qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
                s.peak_ratio = 0
                s.stage = 0
                continue

            if s.stage == STAGE_PROBE and len(closes) >= CONFIRM_BARS + 1:
                # len >= 181: trailing_high needs the 180 closes before
                # the latest one, and closes[-181:-1] is exactly those.
                if close >= trailing_high(closes, CONFIRM_BARS):
                    room = state.weight_room(symbol)
                    add = state.equity * (FULL_BPS_OF_EQUITY - PROBE_BPS_OF_EQUITY) // 10_000
                    add = min(add, room, cash_left)
                    if add >= min_notional:
                        orders.append({"side": "buy", "symbol": symbol,
                                       "notional_quote_units": add,
                                       "max_slippage_bps": MAX_SLIPPAGE_BPS})
                        cash_left -= add
                        s.stage = STAGE_FULL
            continue

        # Flat: entries only once enough history exists, inside entry hours.
        if len(closes) <= CONFIRM_BARS:
            continue
        if hour < ENTRY_HOUR_LO or hour > ENTRY_HOUR_HI:
            continue

        if close >= trailing_high(closes, CONFIRM_BARS):
            size_bps = FULL_BPS_OF_EQUITY
            stage = STAGE_FULL
        elif (close >= trailing_high(closes, PROBE_BARS)
              and close * SMA_BARS >= sum(closes[-SMA_BARS:])):
            size_bps = PROBE_BPS_OF_EQUITY
            stage = STAGE_PROBE
        elif (symbol in DIP_SYMBOLS
              and close * 10_000 <= trailing_high(closes, DIP_BARS) * (10_000 - DIP_BPS)
              and close > closes[-2]):
            size_bps = PROBE_BPS_OF_EQUITY
            stage = STAGE_PROBE
        else:
            continue

        notional = state.equity * size_bps // 10_000
        notional = min(notional, state.weight_room(symbol), cash_left)
        if notional < min_notional:
            continue
        orders.append({"side": "buy", "symbol": symbol,
                       "notional_quote_units": notional,
                       "max_slippage_bps": MAX_SLIPPAGE_BPS})
        cash_left -= notional
        s.stage = stage

    return orders


makefun_bars.run(on_batch)

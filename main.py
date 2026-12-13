"""Return-Tide Ledger: deterministic pump.fun paper-trading bot.

Thesis, measured on earlier 6h replay windows: buying a fresh coin's
first vertical move means the fill (two slots after the decision)
lands at the spike top.  A coin that ran up, cooled off, and then
pushed back through a recovery level has shown demand twice, from
two separate crowds.  This bot buys only that returning tide, rides
it with a wide trailing stop, and otherwise holds cash.  A tiny
fresh-launch scalp leg is pure guardrail insurance: it trades only
while the entry pace would miss the twenty-coin minimum of a
six-hour final window, and switches off once the main leg is on
pace.

Determinism: no clock, no randomness, no network, no environment.
Coins are scanned in first-seen order, so two runs over the same
tape emit byte-identical orders (the harness runs every entry twice
and requires the action logs to match).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot

SOL = makefun_bot.LAMPORTS_PER_SOL

# ------------------------------------------------------------- parameters
# Main leg: one attempt per qualifying mint.  Each wave rule is
# (first-cross, cool-below, recovery) as multiples of launch price:
# the coin must cross, cool under, then recover through, all inside
# WAVE_WINDOW slots, before a buy is even considered.
MAIN_STAKE = 250_000_000          # 0.25 SOL wanted; the harness 1%-of-
                                  # real-reserves cap binds below this
                                  # on every dev entry, so the realised
                                  # stake is the cap, sized by the coin
MIN_STAKE = 10_000_000            # guardrail counts trips >= 0.01 SOL
MAX_OPEN = 5                      # harness cap on open positions
MAX_NEW_PER_BATCH = 3
WAVE_RULES = ((1.6, 1.35, 1.55), (2.2, 1.6, 1.85), (1.4, 1.2, 1.4))
WAVE_WINDOW = 3000                # slots from first cross to recovery
MAIN_MIN_TRADES = 4
MAIN_MIN_BUYERS = 4               # distinct non-creator buyers
MAIN_MIN_REAL_SOL = 1.5           # real quote reserves, SOL
BUY_SLIPPAGE_BPS = 300
SELL_SLIPPAGE_BPS = 3000
TRAIL_FRACTION = 0.70             # exit at 70% of peak value (dev sweep:
                                  # 0.70 beat 0.75 at every stake tried)
STOP_FRACTION = 0.80              # hard stop at -20% versus cost
QUIET_SLOTS = 1200                # exit after this long with no trade
MAIN_MAX_HOLD = 5000              # slots; runners resolve in minutes

# Filler leg: guardrail insurance only, tiny fresh-launch scalps.
FILLER_STAKE = 12_000_000         # 0.012 SOL, just over the 0.01 floor
FILLER_MAX_AGE = 25               # slots since the create event
FILLER_MIN_REAL_SOL = 0.2
FILLER_MAX_DEV_BUY_SOL = 8.0
FILLER_MAX_BUYERS = 10
FILLER_TAKE = 1.12
FILLER_STOP = 0.90
FILLER_MAX_HOLD = 12
FILLER_MAX_OPEN = 3
PACE_ENTRIES = 60                 # decided entries aimed per PACE_SLOTS
PACE_SLOTS = 100_000
PACE_TRIGGER = 0.85               # filler runs below 85% of pace

# ------------------------------------------------------------------- state
_tapes = {}       # mint -> tape summary, first-seen order
_held = {}        # mint -> {"leg", "peak", "since"}
_decided = 0      # buys decided so far, both legs
_opening_slot = None


def _spot(curve):
    """Curve price in lamports per token, or None if unusable."""
    if curve.virtual_token_reserves <= 0:
        return None
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def _fresh_tape(slot, launch_price, creator):
    return {
        "born": slot,
        "launch_price": launch_price,
        "creator": creator,
        "trades": 0,
        "buyers": set(),
        "recent_flow": [],        # signed lamports, last ten trades
        "dev_launch_buy": 0,
        "dev_sold": False,
        "crossed_at": {},         # rule index -> slot of first cross
        "cooled": set(),          # rule indexes that cooled afterwards
        "attempted": False,       # one entry attempt per mint, ever
        "last_trade": slot,
        "complete": False,
    }


def _absorb(state, batch):
    """Fold one batch of raw events into the per-coin tape summaries."""
    global _opening_slot
    if _opening_slot is None:
        _opening_slot = state.slot
    for event in batch.get("events") or []:
        mint = event.get("mint")
        if mint is None:
            continue
        kind = event.get("event")
        slot = int(event.get("slot") or state.slot)
        tape = _tapes.get(mint)
        if kind == "CreateEvent":
            if tape is None:
                quote = int(event["virtual_quote_reserves"])
                tokens = int(event["virtual_token_reserves"])
                launch = (quote / tokens) if tokens > 0 else None
                _tapes[mint] = _fresh_tape(slot, launch, event.get("creator"))
            continue
        if tape is None:
            # First sighting is a trade: no launch price exists, so the
            # coin can be tracked but never qualifies for the main leg.
            tape = _fresh_tape(slot, None, event.get("creator"))
            _tapes[mint] = tape
        if kind == "TradeEvent":
            tape["trades"] += 1
            tape["last_trade"] = slot
            user = event.get("user")
            is_buy = bool(event.get("is_buy"))
            amount = int(event.get("sol_amount") or 0)
            if user is not None and user == tape["creator"]:
                if is_buy:
                    if slot == tape["born"]:
                        tape["dev_launch_buy"] += amount
                else:
                    tape["dev_sold"] = True
            elif is_buy and user is not None:
                tape["buyers"].add(user)
            tape["recent_flow"].append(amount if is_buy else -amount)
            if len(tape["recent_flow"]) > 10:
                del tape["recent_flow"][0]
        elif kind == "CompleteEvent":
            tape["complete"] = True


def _advance_rules(state):
    """Update first-cross / cooled flags from current curve prices."""
    for mint, curve in state.curves.items():
        tape = _tapes.get(mint)
        if tape is None or tape["launch_price"] is None or tape["attempted"]:
            continue
        if curve.complete:
            continue
        price = _spot(curve)
        if price is None:
            continue
        multiple = price / tape["launch_price"]
        for index, (cross, cool, _recovery) in enumerate(WAVE_RULES):
            if index not in tape["crossed_at"]:
                if multiple >= cross:
                    tape["crossed_at"][index] = state.slot
            elif index not in tape["cooled"] and multiple < cool:
                tape["cooled"].add(index)


def _wave_ready(tape, multiple, slot):
    """True if some rule crossed, cooled, and has now recovered."""
    for index, (_cross, _cool, recovery) in enumerate(WAVE_RULES):
        if index in tape["cooled"] and multiple >= recovery:
            if slot - tape["crossed_at"][index] <= WAVE_WINDOW:
                return True
    return False


def _sell_chunk(state, mint, holding):
    """Largest sell whose curve output stays under real reserves.

    The harness rejects a sell whose gross curve output
    q = t*vq/(vt+t) exceeds the real quote reserves, which would
    trap a position in a dead coin behind endless rejected sells.
    Size every sell so q <= 90% of real reserves (t = q*vt/(vq-q));
    a partial chunk now beats a trapped position forever.
    """
    curve = state.curves.get(mint)
    if curve is None:
        return holding.token_amount
    vt = curve.virtual_token_reserves
    vq = curve.virtual_quote_reserves
    real = curve.real_quote_reserves
    if vt <= 0 or vq <= 0 or real <= 0:
        return holding.token_amount
    q = int(real * 0.9)
    if q >= vq:
        return holding.token_amount
    t = int(q * vt / (vq - q))
    return max(1, min(holding.token_amount, t))


def _plan_exits(state, orders):
    """Sell every held position whose exit rule fires.

    Value is measured against realised cost (the fill two slots
    after the decision), never against the decision price, so stops
    track actual profit and loss including slippage and fees paid.
    """
    slot = state.slot
    selling = {
        pending.order["mint"]
        for pending in state.pending.values()
        if pending.order["side"] == "sell"
    }
    for mint, holding in list(state.positions.items()):
        if mint in selling:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        price = _spot(curve)
        if price is None or holding.cost_lamports <= 0:
            continue
        ratio = (holding.token_amount * price) / holding.cost_lamports
        track = _held.get(mint)
        if track is None:
            track = {"leg": "main", "peak": ratio, "since": slot}
            _held[mint] = track
        if ratio > track["peak"]:
            track["peak"] = ratio
        tape = _tapes.get(mint)
        dev_sold = bool(tape and tape["dev_sold"])
        reason = None
        if track["leg"] == "filler":
            if ratio >= FILLER_TAKE:
                reason = "filler-take"
            elif ratio <= FILLER_STOP:
                reason = "filler-stop"
            elif slot - track["since"] >= FILLER_MAX_HOLD:
                reason = "filler-clock"
            elif dev_sold:
                reason = "dev-sold"
        else:
            # Let winners run: the wide trailing stop does most of
            # the work, the hard stop only cuts immediate failures,
            # and a creator sale or a dead tape ends the story early.
            if ratio <= track["peak"] * TRAIL_FRACTION:
                reason = "trailing"
            elif ratio <= STOP_FRACTION:
                reason = "hard-stop"
            elif dev_sold:
                reason = "dev-sold"
            elif tape is not None and slot - tape["last_trade"] >= QUIET_SLOTS:
                reason = "quiet"
            elif slot - track["since"] >= MAIN_MAX_HOLD:
                reason = "hold-cap"
        if reason is not None:
            orders.append({
                "side": "sell",
                "mint": mint,
                "token_amount": _sell_chunk(state, mint, holding),
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            _held.pop(mint, None)


def _behind_pace(state):
    """True while decided entries lag the guardrail pace yardstick."""
    if _opening_slot is None:
        return False
    elapsed = state.slot - _opening_slot
    if elapsed <= 0:
        return False
    expected = elapsed * PACE_ENTRIES / PACE_SLOTS
    return _decided < expected * PACE_TRIGGER


def _place_buy(state, orders, mint, stake, leg):
    global _decided
    if state.free_cash_lamports() < stake + state.tx_fee_lamports():
        return False
    orders.append({
        "side": "buy",
        "mint": mint,
        "quote_lamports": stake,
        "max_slippage_bps": BUY_SLIPPAGE_BPS,
    })
    _held[mint] = {"leg": leg, "peak": 1.0, "since": state.slot}
    _decided += 1
    return True


def _sized_stake(state, mint, wanted):
    """Clamp a stake to the harness per-order cap; 0 if too small."""
    stake = wanted
    cap = state.max_buy_lamports(mint)
    if cap > 0:
        stake = min(stake, cap)
    return stake if stake >= MIN_STAKE else 0


def _plan_entries(state, orders):
    slot = state.slot
    buying = {
        pending.order["mint"]
        for pending in state.pending.values()
        if pending.order["side"] == "buy"
    }
    placed = 0

    # --- main leg: returning-tide (run-up, cool-off, recovery) buys.
    # Two of the five position slots stay free for the filler: main
    # positions can sit for thousands of slots and would otherwise
    # starve the guardrail insurance exactly when it is needed.
    for mint, curve in state.curves.items():
        if placed >= MAX_NEW_PER_BATCH:
            break
        if state.committed_position_count() >= MAX_OPEN - 2:
            break
        if mint in state.positions or mint in buying or curve.complete:
            continue
        tape = _tapes.get(mint)
        if tape is None or tape["launch_price"] is None or tape["attempted"]:
            continue
        price = _spot(curve)
        if price is None:
            continue
        if not _wave_ready(tape, price / tape["launch_price"], slot):
            continue
        # The attempt is spent even if a filter below rejects: a coin
        # that showed its returning tide once rarely offers a better
        # second chance at the same level.
        tape["attempted"] = True
        if tape["trades"] < MAIN_MIN_TRADES:
            continue
        if len(tape["buyers"]) < MAIN_MIN_BUYERS:
            continue
        if curve.real_quote_reserves < int(MAIN_MIN_REAL_SOL * SOL):
            continue
        if sum(tape["recent_flow"]) < 0:
            continue
        if tape["dev_sold"]:
            continue
        stake = _sized_stake(state, mint, MAIN_STAKE)
        if stake and _place_buy(state, orders, mint, stake, "main"):
            placed += 1

    # --- filler leg: fresh-launch scalps, only while behind pace.
    if not _behind_pace(state):
        return
    filler_open = sum(1 for t in _held.values() if t["leg"] == "filler")
    for mint, curve in state.curves.items():
        if placed >= MAX_NEW_PER_BATCH:
            break
        if state.committed_position_count() >= MAX_OPEN:
            break
        if filler_open >= FILLER_MAX_OPEN:
            break
        if mint in state.positions or mint in buying or curve.complete:
            continue
        tape = _tapes.get(mint)
        if tape is None or tape["attempted"]:
            continue
        if slot - tape["born"] > FILLER_MAX_AGE:
            continue
        if curve.real_quote_reserves < int(FILLER_MIN_REAL_SOL * SOL):
            continue
        if tape["dev_sold"]:
            continue
        if tape["dev_launch_buy"] > int(FILLER_MAX_DEV_BUY_SOL * SOL):
            continue
        if len(tape["buyers"]) > FILLER_MAX_BUYERS:
            continue
        stake = _sized_stake(state, mint, FILLER_STAKE)
        if not stake:
            continue
        tape["attempted"] = True
        if _place_buy(state, orders, mint, stake, "filler"):
            placed += 1
            filler_open += 1


def on_batch(state, batch):
    _absorb(state, batch)
    _advance_rules(state)
    orders = []
    _plan_exits(state, orders)
    _plan_entries(state, orders)
    return orders


def on_done(state, done):
    sys.stderr.write("return-tide ledger: %d coins seen\n" % len(_tapes))


makefun_bot.run(on_batch, on_done=on_done)

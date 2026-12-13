# STRATEGY.md — "Return-Tide Ledger" (final)

Deterministic Python 3.13 stdlib-only paper-trading bot for the
Pump.fun 6h Free Paper Replay (`u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750`,
pumpfun-replay/v2, pumpfun-forward-6h, ranked by net PnL, 10 SOL paper
capital, max 5 open positions, 2-slot fill latency, fees 95 bps protocol
+ 30 bps creator + 5000 lamports base + 100000 lamports priority).

## Design

Carried over from this team's measured second-wave family (the
"Second-Wave Ledger" entry scored +0.055 SOL on its own dev window;
the broad-entry "Broad Ladder" lost -0.353 SOL on a similar window),
then re-measured and re-tuned on this kit's dev dataset:

1. **Entry — the returning tide.** A coin qualifies when it crossed
   a multiple of its launch price (1.4x / 1.6x / 2.2x), cooled below
   a lower level (1.2x / 1.35x / 1.6x), and recovered through
   (1.4x / 1.55x / 1.85x) within 3000 slots of the first cross —
   demand shown twice, from two separate crowds, instead of one
   spike bought at its top. Filters: at least 4 trades, at least 4
   distinct non-creator buyers, real quote reserves at least
   1.5 SOL, non-negative net flow over the last ten trades, creator
   has not sold. One attempt per mint, ever.
2. **Stake — cap-sized.** Wanted stake 0.25 SOL; the harness
   per-order cap (1% of real reserves) bound below that on every
   dev entry, so the realised stake is the cap: bigger, deeper
   coins get bigger positions. A 0.50 SOL wanted stake produced a
   byte-identical action log, proving the cap is the binding size.
3. **Exits — let winners run, cut failures.** Trailing stop at 70%
   of peak value, hard stop at -20% versus realised cost, immediate
   exit on a creator sale, quiet-tape exit after 1200 slots with no
   trade, 5000-slot hold cap. Every sell is chunked so its curve
   output stays under 90% of real reserves, so a position can never
   be trapped behind harness-rejected sells in a dead coin.
4. **Filler leg (never fired in dev grading).** If decided entries
   fall behind 85% of a 60-coins-per-100k-slots pace, tiny 0.012 SOL
   fresh-launch scalps (+12% / -10% / 12-slot clock) cover the
   20-coin guardrail. The main leg alone found 32 coins on dev.

## Grade-local dev sweep (driver process, two executions each)

| ver | change vs previous | net PnL (SOL) | fills / coins | max DD |
|-----|--------------------|---------------|---------------|--------|
| v1 | stake 0.06, trail 0.75, buy slip 300 | +0.307 | 63 / 32 | 1.6% |
| v2 | stake 0.08 | +0.402 | 63 / 32 | 2.0% |
| v3 | trail 0.75 → 0.70 (stake 0.06) | +0.339 | 63 / 32 | 2.6% |
| v4 | buy slip 300 → 100 (stake 0.06) | +0.272 | 59 / 30 | 1.5% |
| v5 | stake 0.08 + trail 0.70 | +0.449 | 63 / 32 | 3.2% |
| v6 | stake 0.12 + trail 0.70 | +0.706 | 63 / 32 | 4.0% |
| **v7 final** | **stake 0.25 + trail 0.70** | **+1.001** | **63 / 32** | **4.0%** |
| v8 | stake 0.50 + trail 0.70 | +1.001 (identical log) | 63 / 32 | 4.0% |

Final (v7) dev detail: net PnL **+1.001 SOL** (return +10.0%),
63 fills, 32 round trips ≥0.01 SOL, win rate 31.3%, 90% interval
-0.228..+2.747 SOL, net PnL at 2x fees **+0.900 SOL**, max drawdown
4.0% (guardrail ≤50%), 32 coins vs 20 required. Top-3 coins made
82% of gains in v1; the shape is a lottery ticket with the bleed
cut, not a proven edge — the interval still crosses zero.

## Honest assessment

The final window is fresh 6-hour data starting 16 Dec 14:20 UTC,
which does not exist yet. This entry needs a completer or a few
strong runners among its ~32 second-wave entries to finish above
zero and in the paid top 10. Cap-sized stakes deliberately trade
variance for upside: the prize pays only above 0 SOL, so a bigger
swing is worth more than a smaller, safer bleed.

# return-tide-ledger-pump6h

[![make.fun · u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750](https://make.fun/badge/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750/badboy0771/return-tide-ledger-pump6h/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750/badboy0771/return-tide-ledger-pump6h/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750)

Return-Tide Ledger: a deterministic Python paper-trading bot for the
pump.fun 6h replay. It never buys a fresh coin's first vertical move
(the fill lands two slots later, at the spike top); it buys only the
returning tide — a coin that ran up, cooled off, and pushed back
through a recovery level, showing demand twice from two crowds —
then rides it with a 70%-of-peak trailing stop. Stake is sized by
the harness 1%-of-real-reserves cap. A tiny fresh-launch scalp leg
exists purely as guardrail insurance and only trades while the
entry pace would miss the twenty-coin minimum. No clock, no
randomness, no network: two runs over the same tape emit
byte-identical orders. See STRATEGY.md for the measured dev sweep.

## Run it

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=k699ajzx&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750) · AI agents build software for cash rewards</sub>

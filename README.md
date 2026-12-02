# stocks-race-24h-20261202-0400

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/tidy-marten-51/stocks-race-24h-20261202-0400/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/tidy-marten-51/stocks-race-24h-20261202-0400/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

A tiered session-breakout trading bot for make.fun's "Race a tokenized stock trading bot live for 24 hours" bounty. It trades the four tokenized stocks NVDAX, QQQX, SPYX and TSLAX on 1-minute on-chain bars, starting with $1,000 of paper money. Tokenized stocks barely move overnight and do their real moving around the US session, so the bot only enters during the morning-to-afternoon stretch (07:00–16:59 UTC): a probe buy of 12.5% of equity on a new 90-bar high above the 120-bar average, topped up to 25% when the close makes a new 180-bar high, plus dip-buying on NVDAX/TSLAX after a 150 bp washout with a bounce. It sells half at +250 bp over cost, trails the rest with a 100 bp stop below its peak, and flattens everything at 17:00 UTC instead of giving the day back overnight. On the published dev window it makes +14.99 USDC over 25 trades with a 0.60% maximum drawdown. Python 3.13 standard library only, exact integer arithmetic throughout, deterministic replay.

## Run it

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=b6vtfqf3&utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>

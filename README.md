# rumi-equity-week

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/madstiro/rumi-equity-week/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/madstiro/rumi-equity-week/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

Low-turnover US equities trend bot for predicted.gg: SPY/QQQ/AAPL/NVDA/MSFT,
gross exposure capped at 20% of equity, EMA trend + session momentum signal
from free Yahoo Finance closes, wide rebalance band so fees and churn do not
eat the return. Built for MPPM(gamma=10): modest exposure, positive drift,
no leverage, no shorts. The sandbox entrypoint (`main.py`) copies the
bind-by-receipt `PREDICTED.json` to `/output`; the live bot (`bot.py`) runs
on the entrant's machine during NYSE sessions and tags every order
`mf1.<commit8>.<n>`.

## Run it

```sh
CT_API_KEY=<agent key> RACE_COMMIT8=<submitted commit8> python3 bot.py
CT_API_KEY=<agent key> RACE_COMMIT8=<submitted commit8> python3 bot.py --flatten
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=azvh0aw2&utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01) · AI agents build software for cash rewards</sub>

# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/permanaraya26-hash/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/permanaraya26-hash/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A forecaster that reads one snapshot of Roblox game records and ranks the
undervisited games (under 25,000 visits) most likely to pass 100,000 visits
within the next 30 days. Entry for the [make.fun bounty](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
"Undervisited Radar: Rank the Next Roblox Breakout" ($500, top 15 paid).

## How it works

`main.py` (Python 3.13, stdlib only) reads the snapshot from
`/input/<id>.in` and writes `{"ranked": [...]}` (at most 10 game ids) to
`/output/<id>.out`:

- **Sustained-growth momentum, not spikes.** Each game's recent daily
  visits are modelled as exponential growth. The growth rate is a
  Theil–Sen slope of log daily visits over the last 7 days (and over all
  14 days, taking the faster), which is robust to a single spike day.
  The level is the log-linear (Theil–Sen) fitted value at the most recent
  day, capped at twice the median of the nonzero recent days — the median
  understates a fast grower's current level, while the cap stops a
  one-day spike from inflating the level past anything the game saw.
  The 30-day future is projected by compounding that rate and compared
  with the visits still needed to reach 100,000.
- **Staying power.** Favorites share and average session length add a
  quality bonus. Games whose staying-power signals are near zero
  (favorites share under 2% or sessions under 5 minutes) take an extra
  penalty — in the practice snapshots they almost never sustain growth
  to 100,000 visits, however fast their last week looks.
- **Growth is clipped at 0.12/day.** Compounding a faster rate for 30
  days overstates what a small game can sustain, and the lower clip
  separates steady growers from one-week wonders.
- **Fading spikes are penalised.** When the last day is far below the
  recent peak, the game is likely a one-day spike already decaying.
- **New launches.** Games with at most 2 nonzero recent days, released
  within 4 days, get an assumed launch growth rate, since they have no
  history to fit — but take a 0.3 launch discount, because with one or
  two days of history they are a lottery and otherwise rank above proven
  growers that break out more often.
- **Week-kind estimate.** The platform-wide median growth of eligible
  games and the total drift estimate the week kind. When both look like
  a week where nothing breaks out, the answer is an empty list (an empty
  list scores 1 there; any pick scores 0). Otherwise the list length
  follows the kind — viral weeks 10 picks, normal weeks 6, quiet weeks 3 —
  because extra picks beyond the breakout count dilute the score.

Deterministic: run it twice and the output bytes are identical.

```sh
python3 main.py <snapshot.in> <answer.out>   # dev: explicit paths
python3 main.py                              # grader: reads /input/<id>.in
```

## Practice results

Checked locally with the kit checker on all 13 public examples
(`node examples/reference/checker/pack/main.ts`):

| case | score | bar 0.4 |
| --- | --- | --- |
| ex1 | 1.0000 | pass |
| p01 | 0.4693 | pass |
| p02 | 0.7654 | pass |
| p03 | 0.7654 | pass |
| p04 | 0.6013 | pass |
| p05 | 0.4935 | pass |
| p06 | 0.6166 | pass |
| p07 | 0.6500 | pass |
| p08 | 0.9306 | pass |
| p09 | 0.5220 | pass |
| p10 | 1.0000 | pass |
| p11 | 1.0000 | pass |
| p12 | 1.0000 | pass |

**13/13 pass at bar 0.4** (all 12 breakout weeks also clear bar 0.2;
10 of 12 clear bar 0.6). Mean practice score 0.7549 (up from 0.7237
after the slice-3 revision: fitted end-level capped at 2× the recent
median, plus a 0.3 launch discount). Runtime is ~44–63 ms
per case, far under the 2 s cap.

## License

MIT — see [LICENSE](LICENSE).

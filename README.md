# Breakout Ranker

Given one day's snapshot of game metrics, name the games that will reach
100,000 visits within the next 30 days — best guess first.

## What it does

`main.py` reads every `<id>.in` file in `$MAKEFUN_INPUT_DIR` and writes a
matching `<id>.out` file to `$MAKEFUN_OUTPUT_DIR`:

```
input : {"snapshot_date": str, "games": [{...}, ...]}
output: {"ranked": ["game_id", ...]}     # at most 10 ids
```

Every emitted id is a game whose current `visits` are below 25,000. When the
snapshot looks dead, the answer is an empty list.

## Scoring formula

A pick at 1-based rank `i` earns

```
1 / log2(i + 2)      if the game really broke out, else 0
```

and the total is divided by

```
S = sum_{i=1..max(len(picks), min(len(truth), 10))} 1 / log2(i + 2)
```

Two consequences drive the whole design:

* Picks are heavily front-loaded. Rank 1 is worth 1/log2(3) ≈ 0.63, rank 5 is
  worth 1/log2(7) ≈ 0.36, rank 10 only ≈ 0.29.
* Extra wrong picks shrink the numerator but *grow the denominator*, so they
  hurt twice. Emitting three confident names beats emitting ten hopeful ones.

An empty list scores 1.0 when the snapshot contained no breakouts at all, and 0
otherwise — which is why the quiet-week detector exists at all.

## The quiet-week detector

`is_quiet_snapshot` counts "movers": eligible games whose last 7 days average at
least 1.6× their prior 7 days, with a floor of 5 visits/day so that a game going
from 1 to 2 visits is not a mover. It also computes the field-wide median
growth ratio. A snapshot is called quiet when there is at most one mover **and**
the median ratio is below 1.15. Quiet snapshots return `[]`.

This is deliberately conservative: the cost of guessing wrong on a quiet week is
losing a guaranteed 1.0, while the cost of saying nothing on a busy week is
losing everything anyway.

## Ranking features

For each eligible game `breakout_score` combines:

* **7d/7d growth**, clamped to [0.3, 4.0] so a single noise spike can't win.
  Short histories fall back to 3v4 and then last-vs-first, so a brand-new title
  is not silently pinned at growth 1.0.
* **Relative momentum** — growth divided by the field median trend, which
  discounts games that are merely riding a site-wide tide.
* **Damped projection** — 30 daily compounding steps with per-day decay
  (0.85, eroding by 1.5%/day), then a half-weight extrapolation added to the
  current visit count. Headroom toward 100k is capped at 1.0.
* **Consistency** — the share of recent days that sit at or above the old
  level, which demotes one-day press spikes that a mean would overrate.
  Window means also drop a single value above 1.8× the median before averaging.
* **Engagement** — average session length (capped at 20 minutes) as a proxy for
  retention.
* **Favorite rate** — favorites/visits, scaled so 4% saturates.
* **Freshness** — full credit up to 21 days since release, exponential decay
  after that.

Negative growth applies an explicit penalty. The final list keeps the leader
plus any game within 1.2 points of it, capped at 5 entries, because the score
ladder makes long tails unprofitable.

## Honest limitations

* The 1.6× / 1.15 quiet thresholds and the 1.2 trimming margin are hand-tuned
  guesses, not fitted to labelled outcomes. There is no historical data in this
  project and no backtest.
* `projected_growth` is a heuristic, not a model: it assumes growth decays
  smoothly, which real breakouts (a streamer discovering the game) do not.
* `favorites/visits` is treated as a quality signal, but it also encodes game
  age and genre — a puzzle game and a horror game are not comparable.
* Nothing models day-of-week effects, holidays, or promotional pushes, because
  the snapshot carries no calendar signal beyond `snapshot_date`, which is
  currently unused.
* The feature weights are essentially arbitrary. They order games plausibly but
  have no calibrated probability interpretation.
* The spike guard drops any window value above 1.8× its median. That helps on
  noisy fields but will also discard a genuine step change that happened mid-week.

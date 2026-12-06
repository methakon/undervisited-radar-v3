# NOTES — design log

## Decisions

* Quiet detector fires before any ranking. An empty list is a guaranteed 1.0
  on a dead snapshot and a guaranteed 0.0 on a live one, so the call is binary
  and it is worth gating on evidence rather than hedging.
* The detector needs *both* conditions: at most one mover **and** a field median
  7d/7d ratio under 1.15. Requiring only one of them fired too often on normal
  weeks during manual runs of hand-written fixtures.
* Growth is clamped to [0.3, 4.0]. An unclamped 40× spike from a burst of press
  coverage put a saturated game at rank 1 in early drafts.
* Growth is divided by the field median trend. Without this, every game on a
  seasonal upswing scores positive and the list fills with noise.
* Pick count is capped at 5, and tail picks within 1.2 score points of the
  leader are the only ones kept. The scoring denominator grows with list
  length, so a marginal pick must be near-certain to pay for itself.
* Eligibility is checked in `breakout_score` (visits < 25,000) rather than only
  at output time, so an ineligible game can never receive a positive score.
* Every failure path returns `{"ranked": []}` — bad JSON, missing keys, wrong
  types, empty game lists, even an unexpected exception inside `rank_snapshot`.
* Standard library only, no clock reads, no randomness, so output is identical
  across runs.

## Next improvements

1. Replace hand weights with a logistic fit on labelled historical snapshots;
   the current constants have no probabilistic meaning.
2. Use `snapshot_date` for day-of-week baselines — weekend traffic inflates the
   naive 7d/7d ratio for every game equally, hiding real movers.
3. Short-history handling now falls back to a 3v4 ratio and then last-vs-first,
   so a burst of new titles is not pinned at growth 1.0 — but those ratios are
   noisier than a clean 7v7 and may overrate one lucky launch day.
4. Add an explicit "saturation" term so near-100k games with decelerating
   growth are demoted rather than promoted by raw headroom.
5. Calibrate the quiet threshold per field size; 200 games and 6 games deserve
   different evidence bars for "nothing is happening".
6. Backtest the trimming margin (1.2) — it was chosen by eye and probably
   throws away correct rank-4 picks on strong fields.

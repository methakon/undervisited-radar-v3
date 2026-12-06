"""Breakout game ranker: rank the games most likely to reach 100k visits in
30 days, reading $MAKEFUN_INPUT_DIR/*.in and writing $MAKEFUN_OUTPUT_DIR/*.out.
"""

import json
import math
import os
import statistics

HORIZON_DAYS, TARGET_VISITS, ELIGIBLE_VISITS = 30, 100000, 25000
MAX_PICKS = 10
# Adding a pick only pays if its probability beats its share of denominator
# weight, so the confident list stays short.
MAX_CONFIDENT_PICKS = 5
TRIM_MARGIN = 1.2


def read_snapshot(path):
    """Load one snapshot file, returning a dict or None if unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if not isinstance(data.get("games"), list):
        data["games"] = []
    return data


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def game_features(game):
    """Flatten one game record into the numeric signals we rank on."""
    if not isinstance(game, dict):
        return None
    visits = int(_num(game.get("visits")))
    favorites = int(_num(game.get("favorites")))
    avg_session = _num(game.get("avg_session_min"))
    days_release = int(_num(game.get("days_since_release")))
    series = game.get("daily_visits")
    series = series if isinstance(series, list) else []
    return {
        "id": str(game.get("id", "")),
        "visits": visits,
        "days_release": days_release,
        "daily": [max(0.0, _num(v)) for v in series[-14:]],
        "fav_rate": (favorites / visits) if visits > 0 else 0.0,
        "session_score": min(1.0, avg_session / 20.0),
        "freshness": 1.0 if days_release <= 21 else math.exp(-(days_release - 21) / 60.0),
    }


def _robust_mean(values):
    """Mean of a window with one outsized spike discarded.

    A single press-burst day otherwise reads as explosive growth and outranks
    games that are genuinely, steadily rising.
    """
    if len(values) < 4:
        return sum(values) / len(values) if values else 0.0
    ordered, values = sorted(values), list(values)
    mid = ordered[len(ordered) // 2]
    if mid > 0 and ordered[-1] > 1.8 * mid:
        values.remove(ordered[-1])
    return sum(values) / len(values)


def _growth(feat):
    """Split the series into recent/prior windows; return level, ratio, consistency.

    Two weeks of history gives a clean 7v7 comparison. Shorter series fall back
    to 3v4 and then to last-vs-first, so a brand-new hit is not pinned at 1.0.
    """
    daily = feat["daily"]
    if not daily:
        return 0.0, 0.0, 0.0
    if len(daily) >= 14:
        recent, prior, window = _robust_mean(daily[-7:]), _robust_mean(daily[-14:-7]), daily[-7:]
    elif len(daily) >= 7:
        recent, prior, window = _robust_mean(daily[-3:]), _robust_mean(daily[:-3]), daily[-3:]
    else:
        recent, prior, window = daily[-1], _robust_mean(daily[:-1]), daily[-1:]
    growth = (recent / prior) if prior > 0 else 1.0
    above = sum(1 for v in window if v >= prior) if prior > 0 else len(window)
    return recent, growth, (above / float(len(window)) if window else 0.0)


def field_trend(features):
    """Median growth ratio across the whole field — a robust seasonal baseline."""
    ratios = [_growth(feat)[1] for feat in features if feat["daily"]]
    return statistics.median(ratios) if ratios else 1.0


def is_quiet_snapshot(features, trend):
    """True when nothing in the field shows meaningful momentum."""
    movers = 0
    for feat in features:
        if feat["visits"] >= ELIGIBLE_VISITS or feat["visits"] <= 0 or not feat["daily"]:
            continue
        recent, growth, _ = _growth(feat)
        movers += 1 if (growth >= 1.6 and recent >= 5.0) else 0
    return movers <= 1 and trend < 1.15


def breakout_score(feat, trend):
    """Heuristic score for reaching 100k visits within the horizon."""
    if feat["visits"] >= ELIGIBLE_VISITS or feat["visits"] <= 0:
        return 0.0
    recent, growth, consistency = _growth(feat)
    if recent <= 0:
        return 0.0
    growth = min(max(growth, 0.3), 4.0)  # one noisy day cannot dominate
    relative = growth / max(trend, 0.5)

    # Damped projection: growth compounds for 30 days while its weight decays.
    decay, total, factor = 0.85, 0.0, 1.0
    for _ in range(HORIZON_DAYS):
        factor *= growth
        total += factor * decay
        decay *= 0.985
    projected = feat["visits"] + recent * 7.0 * max(0.0, total - 1.0) * 0.5
    headroom = min(1.0, projected / TARGET_VISITS)

    score = 2.2 * math.log(max(relative, 1e-6))
    score += 1.4 * headroom
    score += 0.9 * feat["session_score"]
    score += 1.1 * min(1.0, feat["fav_rate"] * 25.0)
    score += 0.7 * feat["freshness"]
    score += 0.8 * (consistency - 0.5)
    if growth < 1.0:
        score -= 1.0 * (1.0 - growth)
    return score


def rank_snapshot(snapshot):
    """Return the ordered list of ids we believe will break out."""
    games = snapshot.get("games") if isinstance(snapshot, dict) else []
    features = [f for f in (game_features(g) for g in (games if isinstance(games, list) else []))
                if f is not None]
    trend = field_trend(features)
    if is_quiet_snapshot(features, trend):
        return []
    scored = []
    for feat in features:
        score = breakout_score(feat, trend)
        if score > 0.0:
            scored.append((score, feat["id"]))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    picks = []
    if scored:
        top, limit = scored[0][0], min(MAX_CONFIDENT_PICKS, MAX_PICKS)
        for score, gid in scored:
            if len(picks) >= limit or score < top - TRIM_MARGIN:
                break
            picks.append(gid)
    return picks[:MAX_PICKS]


def run_case(in_path, out_path):
    """Process a single snapshot file end to end; never raises."""
    snapshot, ranked = read_snapshot(in_path), []
    if snapshot is not None:
        try:
            ranked = rank_snapshot(snapshot)
        except Exception:
            ranked = []
    payload = {"ranked": ranked}
    try:
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
    except OSError:
        pass
    return payload


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "")
    if not in_dir or not out_dir:
        return 1
    try:
        os.makedirs(out_dir, exist_ok=True)
        names = sorted(os.listdir(in_dir))
    except OSError:
        return 1
    for name in names:
        if name.endswith(".in"):
            run_case(os.path.join(in_dir, name), os.path.join(out_dir, name[:-3] + ".out"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

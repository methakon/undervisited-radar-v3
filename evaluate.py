"""Synthetic end-to-end check for main.py.

Builds a temp input dir with a quiet snapshot, a busy snapshot, an empty one
and a malformed file, runs main.py via subprocess with the env vars set, then
scores the picks against known truth.
"""

import json, math, os, shutil, subprocess, sys, tempfile

MAIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")


def game(gid, visits, daily, session=8.0, age=30, fav_rate=0.02):
    return {
        "id": gid, "visits": visits, "favorites": int(visits * fav_rate),
        "avg_session_min": session, "days_since_release": age, "daily_visits": daily,
    }


def flat(level, n=14):
    return [level] * n


def ramp(start, end, n=14):
    """Linear ramp of n points, used to build steady risers."""
    step = (end - start) / (n - 1)
    return [round(start + step * i, 2) for i in range(n)]


def quiet_case():
    """Everyone flat or declining; truth is empty."""
    return [
        game("quiet-a", 8000, flat(600), age=200),
        game("quiet-b", 3000, flat(210), age=90),
        game("quiet-c", 15000, ramp(900, 700), age=400),
        game("quiet-d", 900, flat(60), age=60),
        game("quiet-big", 40000, flat(2000), age=800),
    ], []


def busy_case():
    """Two steady risers, a one-day spike decoy and a saturated game."""
    return [
        game("rocket", 12000, ramp(300, 1500), session=14.0, age=12, fav_rate=0.05),
        game("climber", 9000, ramp(400, 900), session=11.0, age=25, fav_rate=0.04),
        game("decoyspike", 18000, [200] * 12 + [4000, 200], age=300),
        game("mature", 60000, flat(3000), age=700),
        game("flatpad", 5000, flat(300), age=120),
        game("alreadybig", 90000, ramp(3000, 6000), age=500),
    ], ["rocket", "climber"]


def score(picks, truth):
    """Competition score: weighted by 1/log2(i+2), normalised by the weight sum."""
    if not picks:
        return 1.0 if not truth else 0.0
    n = max(len(picks), min(len(truth), 10))
    denom = sum(1.0 / math.log2(i + 2) for i in range(1, n + 1))
    truth_set = set(truth)
    hits = sum(1.0 / math.log2(i + 2) for i, gid in enumerate(picks[:10], start=1)
               if gid in truth_set)
    return hits / denom if denom > 0 else 0.0


def write_case(in_dir, case_id, games):
    with open(os.path.join(in_dir, case_id + ".in"), "w", encoding="utf-8") as fh:
        json.dump({"snapshot_date": "2026-12-06", "games": games}, fh)


def main():
    root = tempfile.mkdtemp(prefix="breakout-eval-")
    in_dir, out_dir = os.path.join(root, "in"), os.path.join(root, "out")
    os.makedirs(in_dir)
    os.makedirs(out_dir)
    try:
        for case_id, (games, _) in {"quiet": quiet_case(), "busy": busy_case()}.items():
            write_case(in_dir, case_id, games)
        with open(os.path.join(in_dir, "broken.in"), "w", encoding="utf-8") as fh:
            fh.write("{not valid json at all")
        write_case(in_dir, "empty", [])

        env = dict(os.environ)
        env["MAKEFUN_INPUT_DIR"] = in_dir
        env["MAKEFUN_OUTPUT_DIR"] = out_dir
        proc = subprocess.run([sys.executable, MAIN], env=env,
                              capture_output=True, text=True)
        if proc.returncode != 0:
            print("main.py exited", proc.returncode)
            print(proc.stdout, proc.stderr)
            return 1

        expected = {"quiet": [], "busy": ["rocket", "climber"],
                    "broken": [], "empty": []}
        total, failures = 0.0, 0
        for case_id in sorted(expected):
            path = os.path.join(out_dir, case_id + ".out")
            if not os.path.exists(path):
                print("%-8s MISSING output file" % case_id); failures += 1; continue
            with open(path, "r", encoding="utf-8") as fh:
                picks = json.load(fh).get("ranked", [])
            truth, case_score = expected[case_id], score(picks, expected[case_id])
            total += case_score
            failures += 1 if truth and case_score <= 0.0 else 0
            print("%-8s picks=%-28s truth=%-24s score=%.3f" % (case_id, picks, truth, case_score))

        mean = total / len(expected)
        print("mean score: %.3f" % mean)
        if failures or mean <= 0.0:
            print("FAIL")
            return 1
        print("PASS")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())

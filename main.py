#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of game records from /input/<id>.in and writes a ranked
shortlist of at most 10 eligible game ids (visits < 25,000) to
/output/<id>.out. A breakout is an eligible game reaching 100,000 visits
within 30 days after the snapshot.

Method (built from scratch on the public practice snapshots):
- Each game's recent daily visits are modelled as exponential growth:
  the growth rate is a Theil-Sen slope of log daily visits over the last
  7 days (and over all 14 days, taking the faster of the two), which is
  robust to a single spike day. The level is the median of the nonzero
  recent days, also spike-robust. The 30-day future is projected by
  compounding that rate, and compared with the visits still needed to
  reach 100,000.
- Staying power (favorites share, session length) adds a quality bonus.
  Games whose staying-power signals are near zero (favorites share under
  2% or sessions under 5 minutes) take an extra penalty: in the practice
  snapshots such games almost never sustain growth to 100,000 visits,
  while their raw growth numbers look as strong as real breakouts'.
- The growth rate credited is clipped at 0.12/day: compounding a 0.15/day
  rate for 30 days overstates what a small game can sustain, and the
  lower clip separates steady growers from one-week wonders.
- A fading spike is penalised: when the last day is far below the recent
  peak, the game is likely a one-day spike already decaying.
- Brand-new launches (at most 2 nonzero recent days, released within
  4 days) get a launch growth rate, since they have no history to fit.
- The week kind is estimated from the platform-wide median growth of
  eligible games and the total drift; when both look like a week where
  nothing breaks out, the answer is an empty list (an empty list scores
  1 there, any pick scores 0). Otherwise the list length follows the
  estimated kind: viral weeks get 10 picks, normal weeks 6, quiet weeks 3,
  because extra picks beyond the breakout count dilute the score.

Deterministic: ties break by game id, no randomness, no network, stdlib only.
"""

import json
import math
import os
import statistics
import sys

ELIGIBLE_MAX_VISITS = 25000
BREAKOUT_VISITS = 100000
FORECAST_DAYS = 30
MAX_PICKS = 10

# Fitted constants (tuned on the 12 public practice snapshots; all 13 public
# examples pass at bar 0.4 with these values, 8 of them at bar 0.6).
# Revision (slice 2): R_CLIP 0.15 -> 0.12 and the JUNK_FAV / JUNK_SESSION
# penalty added after measuring each candidate change on all 13 examples:
# the two changes together lift the mean practice score from 0.698 to 0.724
# (p03 0.53 -> 0.77, p09 0.44 -> 0.59) with no case dropping below bar 0.4
# and the three no-breakout weeks still answered with an empty list.
R_CLIP = 0.12          # fastest daily growth rate we credit
R_MIN = -0.02          # slowest daily growth rate we credit
LAUNCH_RATE = 0.08     # assumed daily growth for a brand-new launch
LAUNCH_MAX_NONZERO = 2
LAUNCH_MAX_DAYS = 4
QUALITY_WEIGHT = 1.0
DECAY_WEIGHT = 1.0
DECAY_FLOOR = 0.05
JUNK_FAV = 0.02        # favorites share below this: no staying power
JUNK_FAV_PENALTY = 1.0
JUNK_SESSION = 5.0     # avg session (min) below this: no staying power
JUNK_SESSION_PENALTY = 0.5
ABSTAIN_MED = 0.95     # abstain when median growth below this ...
ABSTAIN_DRIFT = 1.07   # ... and platform drift below this
VIRAL_MED = 1.20
NORMAL_MED = 1.02


def theil_sen(points):
    """Median pairwise slope of (t, log visits) points; 0 when too few."""
    slopes = []
    for i in range(len(points)):
        ti, yi = points[i]
        for j in range(i + 1, len(points)):
            tj, yj = points[j]
            if tj != ti:
                slopes.append((yj - yi) / (tj - ti))
    if not slopes:
        return 0.0
    slopes.sort()
    return slopes[len(slopes) // 2]


def growth_rate(daily, window=7):
    """Robust daily exponential growth rate from the recent window."""
    n = len(daily)
    w = min(window, n)
    recent = daily[n - w:]
    pts = [(i, math.log(y)) for i, y in enumerate(recent) if y > 0]
    rate = theil_sen(pts) if len(pts) >= 3 else 0.0
    if n >= 14:
        pts14 = [(i, math.log(y)) for i, y in enumerate(daily) if y > 0]
        rate14 = theil_sen(pts14) if len(pts14) >= 3 else 0.0
        rate = max(rate, rate14)
    return max(R_MIN, min(R_CLIP, rate))


def score_game(game):
    """Log projected-30-day-visits / visits-needed, plus quality/decay terms."""
    daily = game["daily_visits"]
    n = len(daily)
    w = min(7, n)
    recent = daily[n - w:]
    nonzero = [y for y in recent if y > 0]
    level = statistics.median(nonzero) if nonzero else 0.0
    rate = growth_rate(daily)
    if len(nonzero) <= LAUNCH_MAX_NONZERO and game["days_since_release"] <= LAUNCH_MAX_DAYS:
        rate = max(rate, LAUNCH_RATE)
    peak = max(recent) if recent else 0
    decay = (daily[-1] / peak) if peak > 0 else 0.0

    fav_share = game["favorites"] / game["visits"] if game["visits"] > 0 else 0.0
    quality = (min(fav_share, 0.15) / 0.15 + min(game["avg_session_min"], 30.0) / 30.0) / 2.0

    projected = 0.0
    current = level
    for t in range(FORECAST_DAYS):
        if t > 0:
            current *= 1.0 + rate
        projected += current
    need = BREAKOUT_VISITS - game["visits"]
    score = math.log(max(projected, 1.0) / max(need, 1))
    score += QUALITY_WEIGHT * quality
    # Near-zero staying power: a game almost nobody favorites, or nobody
    # stays in for even 5 minutes, rarely sustains growth to 100k visits,
    # however fast its last week looks. Penalise it outright instead of
    # letting the small quality bonus carry it.
    if fav_share < JUNK_FAV:
        score -= JUNK_FAV_PENALTY
    if game["avg_session_min"] < JUNK_SESSION:
        score -= JUNK_SESSION_PENALTY
    score += DECAY_WEIGHT * math.log(max(decay, DECAY_FLOOR))
    return score


def week_kind(games):
    """(median eligible growth, platform drift) of this snapshot week."""
    ratios = []
    for game in games:
        if game["visits"] >= ELIGIBLE_MAX_VISITS:
            continue
        daily = game["daily_visits"]
        h = len(daily) // 2
        prior = sum(daily[:h])
        recent = sum(daily[h:])
        if prior > 0:
            ratios.append(recent / prior)
    ratios.sort()
    median_growth = ratios[len(ratios) // 2] if ratios else 0.0
    n = len(games[0]["daily_visits"]) if games else 0
    if n >= 2:
        first = sum(sum(g["daily_visits"][: n // 2]) for g in games)
        second = sum(sum(g["daily_visits"][n // 2 :]) for g in games)
        drift = second / first if first > 0 else 1.0
    else:
        drift = 1.0
    return median_growth, drift


def rank_snapshot(snapshot):
    games = snapshot.get("games") or []
    if not games:
        return []
    eligible = [g for g in games if g["visits"] < ELIGIBLE_MAX_VISITS]
    if not eligible:
        return []
    n_days = len(games[0]["daily_visits"]) if games and games[0].get("daily_visits") else 0
    median_growth, drift = week_kind(games)
    # A week where nothing breaks out: abstain with an empty list.
    if n_days >= 14 and median_growth < ABSTAIN_MED and drift < ABSTAIN_DRIFT:
        return []
    if median_growth >= VIRAL_MED:
        limit = 10
    elif median_growth >= NORMAL_MED:
        limit = 6
    else:
        limit = 3
    scored = sorted(
        ((score_game(g), g["id"]) for g in eligible),
        key=lambda item: (-item[0], item[1]),
    )
    return [game_id for _, game_id in scored[:limit]]


def find_case():
    """Resolve (input_path, output_path) for this run.

    Grader: /input holds exactly one <id>.in; answer goes to /output/<id>.out.
    Dev: main.py <input.in> <output.out> reads/writes those paths directly.
    """
    if len(sys.argv) >= 3:
        return sys.argv[1], sys.argv[2]
    input_dir = "/input"
    case_id = None
    if len(sys.argv) >= 2:
        case_id = sys.argv[1]
    if case_id is None and os.path.isdir(input_dir):
        names = sorted(f for f in os.listdir(input_dir) if f.endswith(".in"))
        if names:
            case_id = names[0][:-3]
    if case_id is None:
        raise SystemExit("no input case found")
    return os.path.join(input_dir, case_id + ".in"), os.path.join(
        "/output", case_id + ".out"
    )


def main():
    in_path, out_path = find_case()
    ranked = []
    try:
        with open(in_path, "r", encoding="utf-8") as fh:
            snapshot = json.load(fh)
        ranked = rank_snapshot(snapshot)
    except Exception:
        ranked = []
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": ranked}, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()

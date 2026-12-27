"""Player ratings, best-23 selection and team ratings. All ratings are points of margin per game."""
import json, os
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
POSITIONS = ["Key Defender", "Gen. Defender", "Midfielder", "Ruck", "Mid-Forward", "Gen. Forward", "Key Forward"]
API_POS = {"KEY_DEFENDER": "Key Defender", "MEDIUM_DEFENDER": "Gen. Defender", "MIDFIELDER": "Midfielder",
           "RUCK": "Ruck", "MIDFIELDER_FORWARD": "Mid-Forward", "MEDIUM_FORWARD": "Gen. Forward",
           "KEY_FORWARD": "Key Forward"}
TEAM = {"Brisbane Lions": "Brisbane", "Adelaide Crows": "Adelaide", "GWS GIANTS": "Greater Western Sydney",
        "Geelong Cats": "Geelong", "Gold Coast SUNS": "Gold Coast", "Sydney Swans": "Sydney",
        "West Coast Eagles": "West Coast"}

# 18 on the ground + 5 on the bench = 23
FIELD = {"Key Defender": 2, "Gen. Defender": 4, "Midfielder": 5, "Ruck": 1, "Gen. Forward": 4, "Key Forward": 2}
BENCH = 5
BENCH_MAX = {"Ruck": 1, "Key Defender": 1, "Key Forward": 1}     # no bench full of talls
CAN_PLAY = {"Mid-Forward": {"Midfielder", "Gen. Forward"}}
OUT_OF_POSITION = 3.0      # points lost when a side has to plug a hole with the wrong type
BENCH_WEIGHT = 0.75        # bench players get roughly three quarters of a starter's ground time

SHRINK = 4                 # "phantom" games at the prior: stops a 2-game wonder topping the list
CARRY = 4                  # most games' worth of evidence last season can add to that prior
SC_BLEND = 0.25            # share of SuperCoach in the rating; the rest is AFL Player Ratings


def load():
    raw = {n: json.load(open(os.path.join(DATA, n + ".json"))) for n in ("player_stats", "squads", "ladders")}
    seasons = {}
    for y, d in raw["player_stats"].items():
        d = pd.DataFrame(d).drop_duplicates("PlayerId").set_index("PlayerId")
        num = [c for c in d if c not in ("Player", "Team", "Position")]
        d[num] = d[num].apply(pd.to_numeric, errors="coerce")
        seasons[int(y)] = d
    ladders = {int(y): pd.DataFrame(t).assign(team=lambda x: x.team.replace(TEAM)).set_index("team")
               for y, t in raw["ladders"].items()}
    squads = pd.DataFrame(raw["squads"]).drop_duplicates("id").set_index("id")
    squads["team"] = squads.team.replace(TEAM)
    squads["position"] = squads.position.map(API_POS)
    return seasons, squads, ladders


def raw_score(d, blend):
    """Per-game impact. SuperCoach is rescaled, position by position, to the Player Ratings scale."""
    reg = d[d.Matches >= 8]
    rp, sc = reg.groupby("Position").RatingPoints_Avg, reg.groupby("Position").Supercoach_Avg
    z = (d.Supercoach_Avg - d.Position.map(sc.mean())) / d.Position.map(sc.std())
    sc_pts = d.Position.map(rp.mean()) + z * d.Position.map(rp.std())
    return (1 - blend) * d.RatingPoints_Avg + blend * sc_pts


def rate(seasons, year, position=None, blend=SC_BLEND, shrink=SHRINK, carry=CARRY):
    """Rate everyone seen in `year` or the season before.

    quality = weighted mean of this season (n games), last season (up to `carry` games) and a
              fringe player's level (`shrink` games).
    value   = quality minus the replacement level at the position, so positions are comparable.
    """
    now, prev = seasons[year], seasons.get(year - 1)
    s_now = raw_score(now, blend)
    pos = now.Position.copy()
    games = now.Matches.astype(float)
    if prev is not None:
        s_prev, g_prev = raw_score(prev, blend), prev.Matches.clip(upper=carry).astype(float)
        idx = now.index.union(prev.index)
        pos = pos.reindex(idx).fillna(prev.Position)
    else:
        idx, s_prev, g_prev = now.index, pd.Series(dtype=float), pd.Series(dtype=float)
    if position is not None:                    # few/no games this year: trust the club-list position
        few = games.reindex(idx).fillna(0) < 5
        pos = pos.where(~few, position.reindex(idx).fillna(pos))
    fringe = s_now[now.Matches <= 6].groupby(now.Position).median()
    n, m = games.reindex(idx).fillna(0), g_prev.reindex(idx).fillna(0)
    if prev is not None:                        # missed the whole year: lean on all of last season instead
        m = m.where(n > 0, prev.Matches.reindex(idx).fillna(0))
    q = (n * s_now.reindex(idx).fillna(0) + m * s_prev.reindex(idx).fillna(0) + shrink * pos.map(fringe)) / (n + m + shrink)
    out = pd.DataFrame({"position": pos, "games": n.astype(int), "quality": q})
    # replacement level: the first player who misses out league-wide (18 clubs x starters + bench share)
    need = {"Key Defender": 45, "Gen. Defender": 90, "Midfielder": 110, "Ruck": 24, "Gen. Forward": 85, "Key Forward": 45}
    repl = {}
    for p, k in need.items():
        v = out.quality[out.position == p].sort_values(ascending=False)
        repl[p] = v.iloc[min(k, len(v) - 1)]
    repl["Mid-Forward"] = (repl["Midfielder"] + repl["Gen. Forward"]) / 2
    out["value"] = out.quality - out.position.map(repl)
    return out, repl


def best23(p):
    """Highest-value legal side from a list. p: value + position, indexed by player."""
    p = p.sort_values("value", ascending=False)
    slots = [s for s, k in FIELD.items() for _ in range(k)]
    cost = np.empty((len(p), len(slots)))
    for i, (v, pos) in enumerate(zip(p.value, p.position)):
        for j, s in enumerate(slots):
            ok = s == pos or s in CAN_PLAY.get(pos, ())
            cost[i, j] = -(v if ok else v - OUT_OF_POSITION - 3 * (s == "Ruck"))
    r, c = linear_sum_assignment(cost)
    side = pd.DataFrame({"slot": [slots[j] for j in c], "contrib": -cost[r, c]}, index=p.index[r])
    used, bench = {}, []
    for pid, row in p.drop(side.index).iterrows():
        if len(bench) == BENCH:
            break
        if used.get(row.position, 0) < BENCH_MAX.get(row.position, BENCH):
            used[row.position] = used.get(row.position, 0) + 1
            bench.append((pid, row.value * BENCH_WEIGHT))
    b = pd.DataFrame({"slot": "Interchange", "contrib": [x[1] for x in bench]}, index=[x[0] for x in bench])
    return pd.concat([side, b])


def team_ratings(players):
    """players: value, position, team. Rating = best-23 total relative to the average club."""
    sides = {t: best23(g) for t, g in players.groupby("team")}
    tot = pd.Series({t: s.contrib.sum() for t, s in sides.items()})
    return (tot - tot.mean()).sort_values(ascending=False), sides

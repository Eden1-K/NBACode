"""Download everything the model needs into data/ (safe to re-run; replaces the cached copies).

  player season stats + 2026 positions : wheeloratings.com  (includes the official AFL Player Ratings)
  current club lists                   : AFL API            (after the 2026 trades, drafts and delistings)
  ladders, used only for backtesting   : api.squiggle.com.au
"""
import json, os
from concurrent.futures import ThreadPoolExecutor
import requests

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SEASONS = range(2022, 2027)
LIST_SEASON_ID = 102            # AFL API id of the 2027 season, i.e. the lists as they stand now
HEAD = {"User-Agent": "afl-rankings/1.0"}
KEEP = ["PlayerId", "Player", "Team", "Position", "Age", "Matches", "RatingPoints_Avg", "Supercoach_Avg",
        "CoachesVotes_Total", "TimeOnGround", "Disposals", "Goals_Avg", "TotalClearances", "Intercepts",
        "Tackles", "ScoreInvolvements", "MetresGained", "Hitouts"]


def get(url):
    r = requests.get(url, headers=HEAD, timeout=60)
    r.raise_for_status()
    return r.json()


def season(y):
    d = get(f"https://www.wheeloratings.com/src/afl_stats/player_stats/afl/{y}.json")["Data"]
    return {k: d[k] for k in KEEP}


def squad(team_id):
    s = get(f"https://aflapi.afl.com.au/afl/v2/squads?teamId={team_id}&compSeasonId={LIST_SEASON_ID}")["squad"]
    return [dict(id=p["player"]["providerId"], name=f'{p["player"]["firstName"]} {p["player"]["surname"]}',
                 team=s["team"]["name"], position=p.get("position"), born=p["player"].get("dateOfBirth"))
            for p in s["players"]]


def ladder(y):
    return [dict(team=t["name"], rank=t["rank"], wins=t["wins"], played=t["played"],
                 margin=(t["for"] - t["against"]) / t["played"])
            for t in get(f"https://api.squiggle.com.au/?q=standings;year={y}")["standings"]]


def main():
    os.makedirs(DATA, exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        stats = dict(zip(map(str, SEASONS), ex.map(season, SEASONS)))
        squads = [p for s in ex.map(squad, range(1, 19)) for p in s]
        ladders = dict(zip(map(str, SEASONS), ex.map(ladder, SEASONS)))
    if len({p["team"] for p in squads}) != 18:
        raise SystemExit("Did not get all 18 lists - keeping the old data")
    for name, obj in (("player_stats", stats), ("squads", squads), ("ladders", ladders)):
        with open(os.path.join(DATA, name + ".json"), "w") as f:
            json.dump(obj, f, separators=(",", ":"))
    print(f"{len(squads)} listed players, {len(stats)} seasons of stats")


if __name__ == "__main__":
    main()

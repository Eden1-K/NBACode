"""Rank every listed player by position, pick each club's best 23, rank the clubs.  python run.py [--fetch]"""
import json, os, sys
import pandas as pd
import model

HERE = os.path.dirname(os.path.abspath(__file__))
YEAR = 2026


def build():
    seasons, squads, ladders = model.load()
    now = seasons[YEAR]
    r, repl = model.rate(seasons, YEAR, position=squads.position)
    p = squads.join(r.rename(columns={"position": "pos26"}))
    p["position"] = p.pos26.fillna(p.position)
    p["games"] = p.games.fillna(0).astype(int)
    p["status"] = "2026"
    p.loc[p.games == 0, "status"] = "estimate"           # only 2025 form to go on
    p.loc[p.value.isna(), "status"] = "unrated"          # no AFL game in 2025 or 2026
    p = p.join(now[["Team", "RatingPoints_Avg", "Supercoach_Avg", "CoachesVotes_Total", "Disposals", "Goals_Avg"]])
    played = p[p.status == "2026"]
    p["overall_rank"] = played.value.rank(ascending=False, method="first")
    p["position_rank"] = played.groupby("position").value.rank(ascending=False, method="first")

    rated = p.dropna(subset=["value"])
    cur, sides = model.team_ratings(rated)
    # same exercise with everyone at the club they actually played for in 2026
    old = r[r.games > 0].join(now.Team.rename("team"))
    asplayed, _ = model.team_ratings(old)
    lad = ladders[YEAR]
    teams = pd.DataFrame({"rating": cur, "rating_2026_side": asplayed, "ladder_2026": lad["rank"],
                          "margin_2026": lad.margin})
    teams["rank"] = teams.rating.rank(ascending=False).astype(int)
    teams["rank_2026_side"] = teams.rating_2026_side.rank(ascending=False).astype(int)
    p["best23"] = pd.concat([s.slot for s in sides.values()])
    line = {"Key Defender": "DEF", "Gen. Defender": "DEF", "Midfielder": "MID", "Ruck": "RUCK",
            "Gen. Forward": "FWD", "Key Forward": "FWD", "Interchange": "BENCH"}
    lines = pd.DataFrame({t: s.contrib.groupby(s.slot.map(line)).sum() for t, s in sides.items()}).T
    teams = teams.join(lines - lines.mean()).sort_values("rank")
    assert all(len(s) == 23 for s in sides.values()) and len(teams) == 18
    return p, teams


def main():
    if "--fetch" in sys.argv:
        import fetch
        fetch.main()
    p, teams = build()
    out = os.path.join(HERE, "docs")
    os.makedirs(out, exist_ok=True)
    cols = ["overall_rank", "position", "position_rank", "name", "team", "Team", "games", "value", "quality",
            "RatingPoints_Avg", "Supercoach_Avg", "CoachesVotes_Total", "Disposals", "Goals_Avg", "status", "best23"]
    t = p[cols].rename(columns={"Team": "club_2026", "RatingPoints_Avg": "afl_rating", "Supercoach_Avg": "supercoach",
                                "CoachesVotes_Total": "coaches_votes", "Disposals": "disposals", "Goals_Avg": "goals"})
    for c in ("overall_rank", "position_rank"):
        t[c] = t[c].astype("Int64")
    order = {"2026": 0, "estimate": 1, "unrated": 2}
    t = t.assign(o=t.status.map(order)).sort_values(["o", "value", "name"], ascending=[True, False, True]).drop(columns="o").round(2)
    t.to_csv(os.path.join(out, "players.csv"), index=False)
    teams = teams.round(2).rename_axis("team").reset_index()
    teams.to_csv(os.path.join(out, "teams.csv"), index=False)
    bt = json.load(open(os.path.join(HERE, "data", "backtest.json")))
    data = json.dumps({"players": json.loads(t.to_json(orient="records")), "teams": json.loads(teams.to_json(orient="records")),
                       "positions": model.POSITIONS, "backtest": bt}, separators=(",", ":")).replace("</", "<\\/")
    page = open(os.path.join(HERE, "template.html")).read().replace("/*DATA*/null", data)
    open(os.path.join(out, "index.html"), "w").write(page)
    print(teams.to_string(index=False))
    for pos in model.POSITIONS:
        x = t[(t.position == pos) & (t.status == "2026")].head(8)
        print(f"\n{pos}: " + ", ".join(f"{a}. {n} ({v:.1f}, {g}g)" for a, n, v, g in zip(x.position_rank, x["name"], x.value, x.games)))
    print("\n", t.status.value_counts().to_dict())


if __name__ == "__main__":
    main()

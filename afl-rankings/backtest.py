"""How much should you trust this? Writes data/backtest.json.

forecast : rate players on season Y only, put them on the clubs they played for in Y+1, pick each best 23,
           compare with Y+1 average margins. Players new in Y+1 count as replacement level.
same_year: best 23 v the same season's margins (partly circular: ratings are earned in those games).
"""
import json, os
import numpy as np
import pandas as pd
import model


def forecast(seasons, ladders, **kw):
    rows = []
    for y in range(2022, 2026):
        p, _ = model.rate(seasons, y, **kw)
        nxt = seasons[y + 1]
        p = p.reindex(nxt.index)
        p["position"], p["team"] = p.position.fillna(nxt.Position), nxt.Team
        p["value"] = p.value.fillna(0)
        r, _ = model.team_ratings(p)
        rows.append(pd.DataFrame({"year": y + 1, "rating": r, "margin": ladders[y + 1].margin,
                                  "last_margin": ladders[y].margin}))
    return pd.concat(rows)


def same_year(seasons, ladders, **kw):
    rows = []
    for y in range(2022, 2027):
        p, _ = model.rate(seasons, y, **kw)
        p = p[p.games > 0].join(seasons[y].Team.rename("team"))
        r, _ = model.team_ratings(p)
        rows.append(pd.DataFrame({"year": y, "rating": r, "margin": ladders[y].margin}))
    return pd.concat(rows)


def summary(t, col="rating"):
    by = t.groupby("year")
    return dict(correlation=round(float(np.corrcoef(t[col], t.margin)[0, 1]), 3),
                mean_rank_error=round(float((by[col].rank() - by.margin.rank()).abs().mean()), 2),
                team_seasons=len(t))


if __name__ == "__main__":
    seasons, _, ladders = model.load()
    print("blend shrink carry  forecast  same-year")
    for b in (0, .25, .5, 1):
        for s, c in ((4, 0), (4, 4), (4, 8), (8, 4)):
            kw = dict(blend=b, shrink=s, carry=c)
            print(b, s, c, summary(forecast(seasons, ladders, **kw)), summary(same_year(seasons, ladders, **kw))["correlation"])
    f, s = forecast(seasons, ladders), same_year(seasons, ladders)
    res = dict(forecast=summary(f), baseline_last_years_margin=summary(f, "last_margin"), same_year=summary(s))
    json.dump(res, open(os.path.join(model.DATA, "backtest.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))

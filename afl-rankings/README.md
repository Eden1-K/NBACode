# AFL 2026 player and team rankings

Ranks every AFL-listed player against others in their position on their 2026 season, picks each club's
best 23 from its current list, and ranks the 18 clubs on it. Open `docs/index.html` for the results.

```
pip install -r requirements.txt
python run.py            # rebuild docs/ from the cached data
python run.py --fetch    # download fresh data first
python backtest.py       # re-test the settings
```

## Method
1. **Player quality**: 75% official AFL Player Ratings points per game, 25% SuperCoach (rescaled to match).
   Small samples are pulled towards a fringe player's level, using up to 4 games of 2025 form as well.
2. **Position**: the position played in 2026 (7 types); the club-list position if under 5 games.
3. **Value**: quality above the replacement player in that position, so positions can be compared.
4. **Best 23**: 2 key defenders, 4 general defenders, 5 midfielders (wings included), 1 ruck, 4 general
   forwards, 2 key forwards, plus a bench of 5. Mid-forwards can fill either role.
5. **Club rating**: total value of the 23 (bench counts 75%), relative to the average club.

## Limits
- Everyone is assumed fit; injuries and suspensions are ignored.
- Players with no 2026 games are estimated from 2025 and not given a rank. Players with no AFL games in
  2025 or 2026 are listed as unrated and never picked.
- It adds up individuals. Team defence, coaching and cohesion are invisible to it: Fremantle finished 1st
  on the 2026 ladder and rates 11th here.
- Backtest results are in `data/backtest.json`. The settings were compared on those same seasons, though
  the alternatives scored almost the same.

## Files
`fetch.py` downloads, `model.py` rates and selects, `backtest.py` tests, `run.py` writes `docs/`.
Sources: wheeloratings.com, the AFL API, api.squiggle.com.au.

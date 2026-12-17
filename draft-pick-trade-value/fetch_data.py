"""Build data/raw/historical_draft_outcomes.csv from the public nflverse draft_picks release.

NFL draft classes 2000 to 2020 (5,350 picks) with Pro-Football-Reference career outcomes.
Run once before analysis.py:

    python fetch_data.py
"""
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
URL = "https://github.com/nflverse/nflverse-data/releases/download/draft_picks/draft_picks.csv"
OUT = ROOT / "data" / "raw" / "historical_draft_outcomes.csv"
SRC = ROOT / "data" / "raw" / "nflverse_draft_picks.csv"

SRC.parent.mkdir(parents=True, exist_ok=True)
if not SRC.exists():
    print("downloading nflverse draft_picks ...")
    urllib.request.urlretrieve(URL, SRC)

d = pd.read_csv(SRC)
d = d[d.season.between(2000, 2020)]
out = pd.DataFrame({
    "season": d.season, "round": d["round"], "pick": d.pick, "team": d.team,
    "player_name": d.pfr_player_name, "position": d.position, "college": d.college,
    "career_seasons_started": d.seasons_started, "weighted_career_av": d.w_av,
    "career_games": d.games, "career_probowls": d.probowls, "career_allpro_selections": d.allpro,
    "last_season_played": d.to,
    # classes through 2015 have had 10+ seasons to play out; later classes are partial careers
    "career_maturity": ["mature" if s <= 2015 else "partial" for s in d.season],
}).sort_values(["season", "pick"])
out.to_csv(OUT, index=False)
print(f"wrote {OUT.relative_to(ROOT)}: {len(out)} picks, classes {out.season.min()}-{out.season.max()}")

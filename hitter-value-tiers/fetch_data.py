"""Build data/raw/batting_lines.csv from the public Lahman Baseball Database.

2023 MLB hitters with 400+ plate appearances (212 players), one row per player,
stints on different teams combined. Run once before framework.py:

    python fetch_data.py
"""
import urllib.request
from pathlib import Path

import pandas as pd
import pyreadr

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "lahman_cache"
OUT = ROOT / "data" / "raw" / "batting_lines.csv"
URL = "https://raw.githubusercontent.com/cdalzell/Lahman/master/data/{}.RData"
SEASON, MIN_PA = 2023, 400
POS = {"G_c": "C", "G_1b": "1B", "G_2b": "2B", "G_3b": "3B", "G_ss": "SS",
       "G_lf": "LF", "G_cf": "CF", "G_rf": "RF", "G_dh": "DH"}


def lahman(name):
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{name}.RData"
    if not f.exists():
        print(f"downloading Lahman {name} ...")
        urllib.request.urlretrieve(URL.format(name), f)
    return list(pyreadr.read_r(str(f)).values())[0]


bat, people, app = lahman("Batting"), lahman("People"), lahman("Appearances")
b = bat[bat.yearID == SEASON].sort_values(["playerID", "stint"])
cols = ["G", "AB", "H", "X2B", "X3B", "HR", "BB", "IBB", "HBP", "SF", "SH", "SO", "SB", "CS", "GIDP"]
g = b.groupby("playerID")[cols].sum()
g["PA"] = g.AB + g.BB + g.HBP + g.SF + g.SH
g = g[g.PA >= MIN_PA]
g["team"] = b.groupby("playerID").teamID.agg(lambda t: "/".join(sorted(set(t))))

a = app[app.yearID == SEASON].groupby("playerID")[list(POS)].sum()
g["primary_pos"] = a.idxmax(axis=1).map(POS)          # position with the most games, DH included
p = people.set_index("playerID")
g["player_name"] = p.nameFirst + " " + p.nameLast
g["bats"] = p.bats

out = pd.DataFrame({
    "player_id": g.index, "player_name": g.player_name, "team": g.team, "primary_pos": g.primary_pos,
    "bats": g.bats, "G": g.G, "PA": g.PA, "AB": g.AB, "H": g.H,
    "singles": g.H - g.X2B - g.X3B - g.HR, "doubles": g.X2B, "triples": g.X3B, "home_runs": g.HR,
    "walks": g.BB, "intentional_walks": g.IBB, "hit_by_pitch": g.HBP, "sac_fly": g.SF, "sac_hit": g.SH,
    "strikeouts": g.SO, "stolen_bases": g.SB, "caught_stealing": g.CS, "grounded_into_dp": g.GIDP,
}).reset_index(drop=True)
out["AVG"] = (out.H / out.AB).round(3)
out["OBP"] = ((out.H + out.walks + out.hit_by_pitch) / (out.AB + out.walks + out.hit_by_pitch + out.sac_fly)).round(3)
out["SLG"] = ((out.singles + 2 * out.doubles + 3 * out.triples + 4 * out.home_runs) / out.AB).round(3)
out = out.sort_values("PA", ascending=False)
OUT.parent.mkdir(parents=True, exist_ok=True)
out.to_csv(OUT, index=False)
print(f"wrote {OUT.relative_to(ROOT)}: {len(out)} hitters with {MIN_PA}+ PA in {SEASON}")

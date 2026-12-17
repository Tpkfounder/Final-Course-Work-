"""Build data/raw/pitcher_comparable_seasons.csv from the public Lahman Baseball Database.

One row per MLB pitcher-season, 1990 to 2020, for starters (20+ games started) aged 22 to 40,
with the same pitcher's prior-season and next-season workload attached. Run once before analysis.py:

    python fetch_data.py
"""
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadr

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "lahman_cache"
OUT = ROOT / "data" / "raw" / "pitcher_comparable_seasons.csv"
URL = "https://raw.githubusercontent.com/cdalzell/Lahman/master/data/{}.RData"


def lahman(name):
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{name}.RData"
    if not f.exists():
        print(f"downloading Lahman {name} ...")
        urllib.request.urlretrieve(URL.format(name), f)
    return list(pyreadr.read_r(str(f)).values())[0]


pit, people = lahman("Pitching"), lahman("People")
s = (pit.groupby(["playerID", "yearID"])
        .agg(IPouts=("IPouts", "sum"), GS=("GS", "sum"), G=("G", "sum"), BFP=("BFP", "sum"),
             W=("W", "sum"), L=("L", "sum"), SO=("SO", "sum"), BB=("BB", "sum"), HR=("HR", "sum"),
             ER=("ER", "sum"), stints=("stint", "count"))
        .reset_index())
s["IP"] = s.IPouts / 3
s["ERA"] = (s.ER * 27 / s.IPouts).round(2)
p = people.set_index("playerID")
s["pitcher_name"] = s.playerID.map(p.nameFirst + " " + p.nameLast)
# baseball-age convention: age on July 1 of the season
s["age"] = s.yearID - s.playerID.map(p.birthYear) - (s.playerID.map(p.birthMonth) >= 7).astype(int)

d = s[s.yearID.between(1990, 2020) & (s.GS >= 20) & s.age.between(22, 40)].copy()


def attach(df, offset, cols, suffix):
    t = s[["playerID", "yearID"] + cols].copy()
    t["yearID"] -= offset
    t.columns = ["playerID", "yearID"] + [c + suffix for c in cols]
    return df.merge(t, on=["playerID", "yearID"], how="left")


d = attach(d, -1, ["IP", "GS", "BFP"], "_prior")
d = attach(d, 1, ["IP", "GS", "G", "BFP"], "_next")
last_year = s.groupby("playerID").yearID.max()
d["next_season_status"] = np.where(d.IP_next.notna(), "played_mlb",
                                   np.where(d.playerID.map(last_year) > d.yearID, "gap_year", "no_mlb_return"))
for c in ["IP_next", "GS_next", "G_next", "BFP_next"]:
    d[c] = d[c].fillna(0)
d["IP_next"] = d.IP_next.round(1)   # next-season innings are carried to one decimal

cols = ["playerID", "pitcher_name", "yearID", "age", "IP", "GS", "G", "BFP", "W", "L", "SO", "BB", "HR", "ERA",
        "stints", "IP_prior", "GS_prior", "BFP_prior", "IP_next", "GS_next", "G_next", "BFP_next",
        "next_season_status"]
d = d[cols].sort_values(["yearID", "IP"], ascending=[True, False])
OUT.parent.mkdir(parents=True, exist_ok=True)
d.to_csv(OUT, index=False)
print(f"wrote {OUT.relative_to(ROOT)}: {len(d)} pitcher-seasons")

"""Download nflverse play-by-play for 2022 to 2025 and build the analysis input.

Writes data/processed/pbp_clean.csv.gz: every offensive snap (run, pass, punt, field goal,
kneel, spike) with a down and valid EP / WP, regular season and playoffs. About 155,600 plays.
Run once before analysis.py:

    python fetch_data.py
"""
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed" / "pbp_clean.csv.gz"
URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{}.csv.gz"
SEASONS = [2022, 2023, 2024, 2025]
COLS = ["season", "game_id", "play_id", "week", "game_date", "home_team", "away_team", "posteam", "defteam",
        "qtr", "time", "game_seconds_remaining", "quarter_seconds_remaining", "down", "ydstogo", "yardline_100",
        "posteam_type", "posteam_score", "defteam_score", "score_differential", "posteam_timeouts_remaining",
        "defteam_timeouts_remaining", "play_type", "yards_gained", "fourth_down_converted",
        "fourth_down_failed", "field_goal_attempt", "field_goal_result", "kick_distance", "punt_attempt",
        "punt_downed", "punt_out_of_bounds", "touchback", "touchdown", "safety", "return_touchdown",
        "interception", "fumble", "fumble_lost", "ep", "epa", "wp", "wpa", "pass_attempt", "rush_attempt",
        "sack", "return_yards"]
KEEP = {"run", "pass", "punt", "field_goal", "qb_kneel", "qb_spike"}

RAW.mkdir(parents=True, exist_ok=True)
OUT.parent.mkdir(parents=True, exist_ok=True)
parts = []
for yr in SEASONS:
    f = RAW / f"play_by_play_{yr}.csv.gz"
    if not f.exists():
        print(f"downloading {yr} play-by-play ...")
        urllib.request.urlretrieve(URL.format(yr), f)
    d = pd.read_csv(f, usecols=COLS, low_memory=False)
    parts.append(d[d.play_type.isin(KEEP) & d.down.notna() & d.posteam.notna() & d.ep.notna() & d.wp.notna()])
d = pd.concat(parts).sort_values(["game_id", "play_id"]).reset_index(drop=True)
d.to_csv(OUT, index=False, compression="gzip")
print(f"wrote {OUT.relative_to(ROOT)}: {len(d):,} plays, {(d.down == 4).sum():,} fourth downs")

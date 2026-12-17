"""
Draws the one-page sideline chart from data/processed/chart_buckets.csv.
Run after analysis.py:   python make_chart.py
Writes outputs/fourth_down_chart.pdf and outputs/fourth_down_chart.png
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
C = pd.read_csv(os.path.join(HERE, "data", "processed", "chart_buckets.csv"))

COLS = ["1", "2", "3", "4", "5", "6-7", "8-10", "11+"]
# opponent goal at the top, own goal at the bottom: the offense moves up the page
ROWS = ["Opp 5-1", "Opp 10-6", "Opp 15-11", "Opp 20-16", "Opp 25-21", "Opp 30-26", "Opp 35-31",
        "Opp 40-36", "Opp 45-41", "Opp 50-46", "Own 45-49", "Own 40-44", "Own 35-39", "Own 30-34",
        "Own 25-29", "Own 20-24", "Own 15-19", "Own 10-14", "Own 5-9", "Own 1-4"]
LABEL = {"Opp 5-1": "OPP 1-5", "Opp 10-6": "OPP 6-10", "Opp 15-11": "OPP 11-15", "Opp 20-16": "OPP 16-20",
         "Opp 25-21": "OPP 21-25", "Opp 30-26": "OPP 26-30", "Opp 35-31": "OPP 31-35", "Opp 40-36": "OPP 36-40",
         "Opp 45-41": "OPP 41-45", "Opp 50-46": "OPP 46-50", "Own 45-49": "OWN 45-49", "Own 40-44": "OWN 40-44",
         "Own 35-39": "OWN 35-39", "Own 30-34": "OWN 30-34", "Own 25-29": "OWN 25-29", "Own 20-24": "OWN 20-24",
         "Own 15-19": "OWN 15-19", "Own 10-14": "OWN 10-14", "Own 5-9": "OWN 5-9", "Own 1-4": "OWN 1-4"}

INK, INK2, SURF = "#0b0b0b", "#52514e", "#ffffff"
SOLID = {"GO": "#2a78d6", "FG": "#eb6834", "PUNT": "#c9c8c3"}
LIGHT = {"GO": "#b7d3f6", "FG": "#f8c9b4", "PUNT": "#ecebe7"}
TEXT_SOLID = {"GO": "#ffffff", "FG": "#ffffff", "PUNT": INK}

key = {(r.row, r.col): r for r in C.itertuples()}

fig = plt.figure(figsize=(8.5, 11))
ax = fig.add_axes([0.13, 0.13, 0.84, 0.74])
ax.set_xlim(0, len(COLS)); ax.set_ylim(len(ROWS), 0)
ax.axis("off")

GAP = 0.04
for i, rl in enumerate(ROWS):
    for j, cl in enumerate(COLS):
        r = key.get((rl, cl))
        if r is None or not r.valid or not isinstance(r.rec, str):
            ax.add_patch(Rectangle((j + GAP, i + GAP), 1 - 2 * GAP, 1 - 2 * GAP, fc="#f6f6f4", ec="none"))
            continue
        close = bool(r.close)
        fc = LIGHT[r.rec] if close else SOLID[r.rec]
        ax.add_patch(Rectangle((j + GAP, i + GAP), 1 - 2 * GAP, 1 - 2 * GAP, fc=fc, ec="none"))
        if close:
            ax.add_patch(Rectangle((j + GAP, i + GAP), 1 - 2 * GAP, 1 - 2 * GAP, fc="none",
                                   ec=SOLID[r.rec], lw=1.6, hatch="////", alpha=0.55))
        txt = r.rec if not close else r.rec.lower()
        ax.text(j + 0.5, i + 0.53, txt, ha="center", va="center", fontsize=13 if not close else 12,
                fontweight="bold", color=(TEXT_SOLID[r.rec] if not close else INK), family="DejaVu Sans")

# row labels and midfield / red zone markers
for i, rl in enumerate(ROWS):
    ax.text(-0.12, i + 0.53, LABEL[rl], ha="right", va="center", fontsize=10.5, fontweight="bold", color=INK)
ax.plot([-1.3, len(COLS)], [10, 10], color=INK, lw=2.2, clip_on=False)
ax.text(len(COLS) + 0.02, 10, " 50", ha="left", va="center", fontsize=9, color=INK, fontweight="bold")
ax.plot([-1.3, len(COLS)], [4, 4], color=INK2, lw=1, ls=(0, (4, 3)), clip_on=False)
ax.text(len(COLS) + 0.02, 4, " RZ", ha="left", va="center", fontsize=9, color=INK2)
# column headers
for j, cl in enumerate(COLS):
    ax.text(j + 0.5, -0.35, cl, ha="center", va="center", fontsize=15, fontweight="bold", color=INK)
ax.text(len(COLS) / 2, -0.95, "YARDS TO GO", ha="center", va="center", fontsize=10.5, color=INK2, fontweight="bold")
ax.text(-0.12, -0.35, "BALL ON", ha="right", va="center", fontsize=10.5, color=INK2, fontweight="bold")

fig.text(0.05, 0.955, "4TH DOWN CHART", fontsize=24, fontweight="bold", color=INK)
fig.text(0.05, 0.928, "Normal game: 1st to 3rd quarter, score within 8.  Built on 2022-2025 NFL play-by-play.",
         fontsize=10, color=INK2)

# legend
ly = 0.093
def chip(x, rec, close, label):
    a = fig.add_axes([x, ly, 0.035, 0.022]); a.axis("off"); a.set_xlim(0, 1); a.set_ylim(0, 1)
    a.add_patch(Rectangle((0, 0), 1, 1, fc=LIGHT[rec] if close else SOLID[rec], ec="none"))
    if close:
        a.add_patch(Rectangle((0, 0), 1, 1, fc="none", ec=SOLID[rec], hatch="////", lw=1.2, alpha=0.55))
    fig.text(x + 0.042, ly + 0.011, label, fontsize=9.5, va="center", color=INK)
chip(0.05, "GO", False, "GO: run a play")
chip(0.25, "FG", False, "FG: kick it")
chip(0.43, "PUNT", False, "PUNT")
chip(0.58, "GO", True, "lower case + striped = close call")
fig.text(0.05, ly - 0.016, "Close call: the lean is shown, but the edge is under half a win-probability point or does not hold up "
         "under every check. Coach's judgment.", fontsize=8.5, color=INK2)

fig.text(0.05, 0.058, "SWITCH OFF THE CHART WHEN:", fontsize=10, fontweight="bold", color=INK)
lines = ["4th quarter, trailing by 4+: GO on 4th and 5 or less from anywhere on the field.",
         "4th quarter, tied or leading: take the FG on 4th and 2-5 inside the opp 35. Tied: punt 4th and 2+ in own territory.",
         "Last 2:00 of a half, overtime, or score math (need a TD): use the live calculator, not this chart.",
         "Kicker hurt, wind or rain: shrink FG range and go more. FG range assumes a league-average kicker, out to 63 yds."]
for k, l in enumerate(lines):
    fig.text(0.05, 0.043 - k * 0.0135, "- " + l, fontsize=8.6, color=INK)

os.makedirs(os.path.join(HERE, "outputs"), exist_ok=True)
fig.savefig(os.path.join(HERE, "outputs", "fourth_down_chart.pdf"))
fig.savefig(os.path.join(HERE, "outputs", "fourth_down_chart.png"), dpi=150)
print("chart written")

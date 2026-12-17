"""Cohort base rates for a starting pitcher contract extension.

Run:  python3 fetch_data.py   (once; builds data/raw/pitcher_comparable_seasons.csv from Lahman)
      python3 analysis.py
Reads data/raw/, writes data/processed/*.csv, outputs/summary.json, outputs/run_log.txt.
Every rate in the README and workbook comes from this script. The workbook rebuilds the
same rates with live COUNTIFS formulas, and build_workbook.py checks they agree.
"""
import json
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
PROC.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

LOG = []


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    LOG.append(s)


# ---------------------------------------------------------------- settings
GS_AVAIL = 25            # primary outcome: 25+ starts the following season
SHORT_SEASONS = {1994, 2020}   # strike year (~115 games) and COVID year (60 games)
MAX_HORIZON = 3          # contract-relevant window: next 1, 2, 3 seasons


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (c - h, c + h)


def bb_ip(x):
    """Baseball notation (218.1 = 218 1/3) to true decimal innings."""
    whole = int(x)
    outs = round((x - whole) * 10)
    return whole + outs / 3


# ---------------------------------------------------------------- subject
# The pitcher being evaluated is a hypothetical composite starter (see README). Only his
# workload profile is used, to choose the comparison cohorts.
SUBJ = json.loads((ROOT / "data" / "hypothetical_pitcher.json").read_text())["profile"]
log("Subject profile (hypothetical composite):", SUBJ)

# ---------------------------------------------------------------- comparables
d = pd.read_csv(RAW / "pitcher_comparable_seasons.csv")
log(f"\nComparable rows: {len(d)}  target years {d.yearID.min()}-{d.yearID.max()}  "
    f"pitchers {d.playerID.nunique()}")
log("next_season_status:", d.next_season_status.value_counts().to_dict())

# Data checks
assert not d.duplicated(["playerID", "yearID"]).any()
nxt = d[["playerID", "yearID", "GS", "IP"]].copy()
nxt["yearID"] -= 1
chk = d.merge(nxt, on=["playerID", "yearID"], suffixes=("", "_row_t1"))
log(f"Check: {len(chk)} rows have their t+1 row in the file; GS_next matches that row's GS in "
    f"{(chk.GS_next == chk.GS_row_t1).sum()} of {len(chk)}; IP_next within 0.05 IP in "
    f"{((chk.IP_next - chk.IP_row_t1).abs() < 0.05).sum()} (IP_next is rounded to 1 decimal)")

# Dictionary: next-season fields are 0 when the pitcher did not appear (gap_year, no_mlb_return).
# The file leaves them blank, so fill them with 0 to match the dictionary.
nomlb = d.next_season_status != "played_mlb"
for c in ["IP_next", "GS_next", "G_next", "BFP_next"]:
    d.loc[nomlb, c] = d.loc[nomlb, c].fillna(0)
log(f"Filled blank next-season fields with 0 for {nomlb.sum()} non-played rows; "
    f"blanks left: {d.GS_next.isna().sum()}")

# Two-seasons-back workload (needed for the 3-year workload cohort): pull from the t-1 row
prev = d[["playerID", "yearID", "IP_prior"]].rename(columns={"IP_prior": "IP_prior2"})
prev["yearID"] += 1
d = d.merge(prev, on=["playerID", "yearID"], how="left")

# Chain next-season starts forward. If a pitcher made 25+ starts in t+1 he also made 20+,
# so his t+1 row is in the file and its GS_next gives starts in t+2 (and so on).
gs = d.set_index(["playerID", "yearID"])["GS_next"]
for k in (2, 3):
    key = list(zip(d.playerID, d.yearID + k - 1))
    d[f"GS_next{k}"] = [gs.get(x, float("nan")) for x in key]


def window_ok(year, k):
    """Every outcome season in the window must be a full season and inside the data (<=2020)."""
    yrs = range(year + 1, year + k + 1)
    return year + k <= 2020 and all(y not in SHORT_SEASONS for y in yrs)


for k in (1, 2, 3):
    d[f"elig{k}"] = d.yearID.apply(lambda y: window_ok(y, k)) & (d.age + k <= 40)

d["avail1"] = (d.GS_next >= GS_AVAIL).astype(int)
d["avail2"] = ((d.avail1 == 1) & (d.GS_next2 >= GS_AVAIL)).astype(int)
d["avail3"] = ((d.avail2 == 1) & (d.GS_next3 >= GS_AVAIL)).astype(int)
log(f"Check: rows with 25+ next starts whose t+1 row is missing inside a 2-yr window: "
    f"{((d.avail1 == 1) & d.GS_next2.isna() & d.elig2).sum()} (should be 0)")


def outcome_bucket(r):
    if r.next_season_status == "no_mlb_return":
        return "4 No MLB return"
    if r.next_season_status == "gap_year":
        return "3 Missed season (returned later)"
    if r.GS_next >= GS_AVAIL:
        return "1 Available (25+ GS)"
    return "2 Partial (<25 GS)"


d["outcome"] = d.apply(outcome_bucket, axis=1)


# ---------------------------------------------------------------- cohorts
def cohort_mask(df, age_lo, age_hi, ip_min, years_req, yr_lo=1990, yr_hi=2019):
    m = df.age.between(age_lo, age_hi) & df.yearID.between(yr_lo, yr_hi)
    if ip_min:
        m &= df.IP >= ip_min
        if years_req >= 2:
            m &= df.IP_prior >= ip_min
        if years_req >= 3:
            m &= df.IP_prior2 >= ip_min
    return m


COHORTS = {
    "REF": dict(name="Reference: all starters age 29-33", age_lo=29, age_hi=33, ip_min=0,
                years_req=1),
    "A": dict(name="A: Age 30-32, 200+ IP this season", age_lo=30, age_hi=32, ip_min=200,
              years_req=1),
    "B": dict(name="B: Age 29-33, 190+ IP three straight seasons", age_lo=29, age_hi=33,
              ip_min=190, years_req=3),
    "C": dict(name="C: Cohort B, 2005-2018 seasons only", age_lo=29, age_hi=33, ip_min=190,
              years_req=3, yr_lo=2005, yr_hi=2018),
}


def rate(df, mask, k=1, col=None):
    sub = df[mask & df[f"elig{k}"]]
    col = col or f"avail{k}"
    n, x = len(sub), int(sub[col].sum())
    lo, hi = wilson(x, n)
    return dict(n=n, k=x, rate=x / n if n else float("nan"), lo=lo, hi=hi,
                pitchers=sub.playerID.nunique())


log("\n=== COHORT BASE RATES (outcome: 25+ GS in each season of the window) ===")
summary = {"subject": SUBJ, "cohorts": {}}
rows = []
for key, c in COHORTS.items():
    args = {k: v for k, v in c.items() if k != "name"}
    m = cohort_mask(d, **args)
    rec = {"name": c["name"], "criteria": args}
    for k in (1, 2, 3):
        r = rate(d, m, k)
        rec[f"h{k}"] = r
        rows.append(dict(cohort=key, name=c["name"], horizon=k, **r))
    sub1 = d[m & d.elig1]
    rec["mix"] = sub1.outcome.value_counts(normalize=False).sort_index().to_dict()
    rec["median_IP_next"] = float(sub1.IP_next.median())
    rec["share_IP150"] = float((sub1.IP_next >= 150).mean())
    # one row per pitcher (first qualifying season) to remove repeat counting
    first = sub1.sort_values("yearID").drop_duplicates("playerID")
    lo, hi = wilson(int(first.avail1.sum()), len(first))
    rec["first_only"] = dict(n=len(first), rate=float(first.avail1.mean()), lo=lo, hi=hi)
    summary["cohorts"][key] = rec
    log(f"{c['name']}")
    for k in (1, 2, 3):
        r = rec[f"h{k}"]
        log(f"   {k}-yr: {r['rate']:.1%}  ({r['k']}/{r['n']}, {r['pitchers']} pitchers)  "
            f"95% CI {r['lo']:.1%}-{r['hi']:.1%}")
    log(f"   1-yr mix: {rec['mix']}  median IP next {rec['median_IP_next']:.0f}")
    log(f"   first qualifying season per pitcher: {rec['first_only']['rate']:.1%} "
        f"(n={rec['first_only']['n']})")
pd.DataFrame(rows).to_csv(PROC / "cohort_rates.csv", index=False)

# ---------------------------------------------------------------- sensitivity
# Tornado on Cohort B, 1-yr rate: move one criterion at a time through its defensible range.
log("\n=== SENSITIVITY: one criterion at a time, Cohort B, 1-year rate ===")
base = COHORTS["B"]
base_args = {k: v for k, v in base.items() if k != "name"}


def b_rate(gs_thr=GS_AVAIL, **over):
    a = dict(base_args)
    a.update(over)
    m = cohort_mask(d, **a) & d.elig1
    sub = d[m]
    x = int((sub.GS_next >= gs_thr).sum())
    return x / len(sub), len(sub), x


tornado = []
tests = {
    "Outcome: next-season GS threshold (20 to 30)": [dict(gs_thr=t) for t in (20, 30)],
    "Cohort: IP floor (180 to 210)": [dict(ip_min=v) for v in (180, 210)],
    "Cohort: consecutive heavy seasons (1 to 3)": [dict(years_req=v) for v in (1, 3)],
    "Cohort: age window (31 only to 28-34)": [dict(age_lo=31, age_hi=31),
                                               dict(age_lo=28, age_hi=34)],
    "Cohort: era (1990+ to 2005+)": [dict(), dict(yr_lo=2005)],
}
b0 = b_rate()
for label, opts in tests.items():
    vals = [b_rate(**o) for o in opts]
    lo, hi = min(v[0] for v in vals), max(v[0] for v in vals)
    tornado.append(dict(criterion=label, low=lo, high=hi, swing=hi - lo,
                        n_low_end=vals[0][1], n_high_end=vals[1][1]))
    log(f"{label}: {vals[0][0]:.1%} (n={vals[0][1]}) to {vals[1][0]:.1%} (n={vals[1][1]})  "
        f"swing {hi - lo:.1%}")
tornado = sorted(tornado, key=lambda r: -r["swing"])
pd.DataFrame(tornado).to_csv(PROC / "sensitivity_tornado.csv", index=False)
log(f"Largest mover: {tornado[0]['criterion']}")

# Full sweep of the outcome threshold for every cohort and horizon
log("\n=== SWEEP: GS threshold 20..32, 1-year and 3-year rates ===")
sweep = []
for thr in range(20, 33):
    rec = {"gs_threshold": thr}
    for key, c in COHORTS.items():
        args = {k: v for k, v in c.items() if k != "name"}
        m = cohort_mask(d, **args)
        s1 = d[m & d.elig1]
        s3 = d[m & d.elig3]
        rec[f"{key}_1yr"] = float((s1.GS_next >= thr).mean())
        rec[f"{key}_3yr"] = float(((s3.GS_next >= thr) & (s3.GS_next2 >= thr) &
                                   (s3.GS_next3 >= thr)).mean())
    sweep.append(rec)
sweep = pd.DataFrame(sweep)
sweep.to_csv(PROC / "sensitivity_gs_threshold.csv", index=False)
log(sweep.round(3).to_string(index=False))

# IP-based alternative outcome (definition check)
log("\n=== ALTERNATIVE OUTCOME DEFINITIONS, 1-year, each cohort ===")
alt = []
for key, c in COHORTS.items():
    args = {k: v for k, v in c.items() if k != "name"}
    s1 = d[cohort_mask(d, **args) & d.elig1]
    r = dict(cohort=key, n=len(s1),
             gs25=float((s1.GS_next >= 25).mean()),
             ip150=float((s1.IP_next >= 150).mean()),
             ip180=float((s1.IP_next >= 180).mean()),
             gs25_and_ip150=float(((s1.GS_next >= 25) & (s1.IP_next >= 150)).mean()),
             any_mlb=float((s1.next_season_status == "played_mlb").mean()))
    alt.append(r)
    log(r)
pd.DataFrame(alt).to_csv(PROC / "alt_outcomes.csv", index=False)

# 1995 check (144-game season kept in sample)
m = cohort_mask(d, **base_args) & d.elig1
log(f"\nCheck: Cohort B rows whose outcome season is 1995 (144 games, kept): "
    f"{(m & (d.yearID == 1994)).sum()}; reference cohort 1-yr rate without them: "
    f"{d[cohort_mask(d, 29, 33, 0, 1) & d.elig1 & (d.yearID != 1994)].avail1.mean():.1%}")

# Survivorship illustration: what share of age-29-33 starters ever reach Cohort B's bar
ref = d[cohort_mask(d, 29, 33, 0, 1)]
log(f"Survivorship: {cohort_mask(d, **base_args).sum()} of {len(ref)} age 29-33 starter-seasons "
    f"({cohort_mask(d, **base_args).sum() / len(ref):.1%}) clear the 3-year 190 IP bar")

summary["tornado"] = tornado
summary["sweep"] = sweep.to_dict(orient="records")
summary["alt_outcomes"] = alt
summary["settings"] = dict(GS_AVAIL=GS_AVAIL, SHORT_SEASONS=sorted(SHORT_SEASONS))

# ---------------------------------------------------------------- export row-level data
cols = ["playerID", "pitcher_name", "yearID", "age", "GS", "IP", "IP_prior", "IP_prior2",
        "GS_next", "IP_next", "GS_next2", "GS_next3", "next_season_status", "outcome",
        "elig1", "elig2", "elig3", "avail1", "avail2", "avail3"]
d[cols].to_csv(PROC / "comparables_processed.csv", index=False)
(OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
(OUT / "run_log.txt").write_text("\n".join(LOG) + "\n")

# ---------------------------------------------------------------- chart (optional, needs matplotlib)
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
    fig, ax = plt.subplots(figsize=(6.4, 3.9), dpi=200)
    series = [("B", "#257de0", "B: 3 straight 190+ IP", "-"),
              ("A", "#f47230", "A: 200+ IP, age 30-32", "-"),
              ("C", "#00b894", "C: B, 2005-2018 only", "-"),
              ("REF", "#8c8c8c", "All starters 29-33", "--")]
    xs = [1, 2, 3]
    cB = summary["cohorts"]["B"]
    ax.fill_between(xs, [cB[f"h{k}"]["lo"] for k in xs], [cB[f"h{k}"]["hi"] for k in xs],
                    color="#257de0", alpha=0.12, linewidth=0)
    ends = {}
    for key, col, lab, ls in series:
        ys = [summary["cohorts"][key][f"h{k}"]["rate"] for k in xs]
        ax.plot(xs, ys, color=col, lw=2, ls=ls, marker="o", ms=5,
                markeredgecolor="white", markeredgewidth=1.5)
        ends[key] = (ys[-1], lab, col)
    # direct labels at line ends, nudged apart
    offs = {"C": 0.035, "B": 0.0, "A": -0.035, "REF": 0.0}
    for key, (y, lab, col) in ends.items():
        ax.annotate(f"{lab}  {y:.0%}", (3, y), xytext=(8, offs[key] * 260), textcoords="offset points",
                    va="center", fontsize=7.5, color="#191919")
    ax.set_xticks(xs, ["Next season", "Next 2 seasons", "Next 3 seasons"])
    ax.set_xlim(0.8, 3.0)
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.grid(axis="y", color="#e6e6e6", lw=0.8)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#bfbfbf")
    ax.tick_params(colors="#666666", length=0)
    ax.set_title("Share of comparable pitcher-seasons followed by 25+ starts in every season",
                 fontsize=9.5, loc="left", color="#191919")
    fig.text(0.01, 0.01, "MLB starters 1990-2018 (Lahman). Shaded band: 95% interval for Cohort B. "
             "Base rates for comparables, not a forecast for one pitcher.",
             fontsize=6.5, color="#666666")
    fig.subplots_adjust(left=0.08, right=0.72, top=0.9, bottom=0.14)
    fig.savefig(OUT / "availability_by_horizon.png")
    log("\nChart written: outputs/availability_by_horizon.png")
except ImportError:
    log("matplotlib not installed; chart skipped")
(OUT / "run_log.txt").write_text("\n".join(LOG) + "\n")

"""
Fourth-down decision chart.

Rebuilds the fourth-down chart from 2022-2025 NFL play-by-play (nflverse),
compares it to the legacy chart, and estimates what the legacy chart costs
in win probability over a season.

Objective: win probability (WP). Every action is valued as the WP of the
state it leads to, using a surrogate model fit to nflverse's own `wp` column.

Run from this folder:   python fetch_data.py   (once, downloads the play-by-play)
                        python analysis.py
Outputs go to data/processed/ and outputs/.
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "data", "raw", "pbp_extract.xlsx")
CACHE = os.path.join(HERE, "data", "processed", "pbp_clean.csv.gz")
OUT = os.path.join(HERE, "data", "processed")
SEED = 8
N_BOOT = int(os.environ.get("N_BOOT", 100))

# ------------------------------------------------------------ fixed choices
CLOSE_CALL = 0.005      # margin under half a WP point is shown as a close call
N_CONTEXTS = 400        # neutral game contexts averaged for the chart
TD_POINTS = 6.95        # TD plus expected extra point
ELAPSED = {"go_success": 30, "go_fail": 7, "fg": 5, "punt": 9}   # seconds, medians from the data
MAX_FG_YL = 45          # no FG option beyond a 63-yard attempt (few tries past 60)
SELECTION_HAIRCUT = 0.05  # scenario: true go rates 5 points lower than observed


def log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------ data
def load():
    if os.path.exists(CACHE):
        return pd.read_csv(CACHE, compression="gzip")
    if not os.path.exists(RAW):
        raise SystemExit("No play-by-play found. Run `python fetch_data.py` first.")
    from openpyxl import load_workbook
    wb = load_workbook(RAW, read_only=True)
    ws = wb.worksheets[0]
    hdr, rows = None, []
    for r in ws.iter_rows(values_only=True):
        if hdr is None:
            if r[0] is None or str(r[0]).startswith("#"):
                continue          # comment lines at top of the sheet
            hdr = r
            continue
        rows.append(r)
    d = pd.DataFrame(rows, columns=hdr)
    d = d.sort_values(["game_id", "play_id"]).reset_index(drop=True)
    d.drop(columns=["desc"]).to_csv(CACHE, index=False, compression="gzip")
    return d.drop(columns=["desc"])


def prep(d):
    d = d.sort_values(["game_id", "play_id"]).reset_index(drop=True)
    g = d.groupby("game_id")
    for c in ["posteam", "yardline_100", "game_seconds_remaining", "qtr", "score_differential"]:
        d["nx_" + c] = g[c].shift(-1)
    first = g.posteam.first()
    d["rec2h"] = (d.posteam != d.game_id.map(first)).astype(int)   # team that did not get the opening kick
    d["half_sec"] = np.where(d.qtr <= 2, d.game_seconds_remaining - 1800, d.game_seconds_remaining)
    d["home"] = (d.posteam_type == "home").astype(int)
    return d


# ------------------------------------------------------------ WP surrogate
WP_F = ["score_differential", "game_seconds_remaining", "half_sec", "yardline_100", "ydstogo",
        "posteam_timeouts_remaining", "defteam_timeouts_remaining", "home", "dtr", "rec2h_live"]
WP_MONO = [1, 0, 0, -1, -1, 1, -1, 0, 1, 0]


def wp_features(x):
    x = x.copy()
    x["dtr"] = x.score_differential * np.exp(4 * (3600 - x.game_seconds_remaining) / 3600)
    x["rec2h_live"] = np.where(x.game_seconds_remaining > 1800, x.rec2h, 0)  # only matters in the 1st half
    return x[WP_F]


def fit_wp(d):
    t = d[(d.down == 1) & (d.qtr <= 4)].copy()
    games = np.sort(t.game_id.unique())
    rng = np.random.default_rng(SEED)
    test = set(rng.choice(games, len(games) // 5, replace=False))
    tr, te = t[~t.game_id.isin(test)], t[t.game_id.isin(test)]
    kw = dict(max_iter=600, learning_rate=0.05, max_leaf_nodes=48, min_samples_leaf=40,
              monotonic_cst=WP_MONO, random_state=SEED)
    m = HistGradientBoostingRegressor(**kw).fit(wp_features(tr), tr.wp)
    p = m.predict(wp_features(te))
    val = {"n_train": int(len(tr)), "n_test": int(len(te)),
           "rmse": float(np.sqrt(np.mean((p - te.wp) ** 2))), "mae": float(np.mean(np.abs(p - te.wp)))}
    m = HistGradientBoostingRegressor(**kw).fit(wp_features(t), t.wp)   # final fit on all games
    return m, val


def wp_offense(m, sd, gsr, yl, ytg, to_us, to_them, home, rec2h):
    """WP for the team that has the ball, first down."""
    gsr = np.maximum(gsr, 1)
    half = np.where(gsr > 1800, gsr - 1800, gsr)
    x = pd.DataFrame({"score_differential": sd, "game_seconds_remaining": gsr, "half_sec": half,
                      "yardline_100": yl, "ydstogo": ytg, "posteam_timeouts_remaining": to_us,
                      "defteam_timeouts_remaining": to_them, "home": home, "rec2h": rec2h})
    return np.clip(m.predict(wp_features(x)), 0.0005, 0.9995)


def wp_defense(m, sd, gsr, opp_yl, to_us, to_them, home, rec2h):
    """Our WP when the opponent has first and ten at opp_yl (their yardline_100)."""
    opp_yl = np.clip(opp_yl, 1, 99)
    return 1 - wp_offense(m, -sd, gsr, opp_yl, np.minimum(10, opp_yl), to_them, to_us, 1 - home, 1 - rec2h)


# ------------------------------------------------------------ empirical inputs
def go_plays(d):
    p = d[d.down.isin([3, 4]) & d.play_type.isin(["pass", "run"]) & (d.qtr <= 4)].copy()
    p["conv"] = np.where(p.down == 4, p.fourth_down_converted, (p.yards_gained >= p.ydstogo).astype(float))
    p["g2g"] = (p.ydstogo >= p.yardline_100).astype(int)
    p["is4"] = (p.down == 4).astype(int)
    p["lytg"] = np.log(p.ydstogo.clip(1, 30))
    return p


PRIOR_K = 50   # weight of the third-down rate, in fourth-down attempts


def _iso_decreasing(y, w):
    """Weighted pool-adjacent-violators: closest non-increasing sequence."""
    y = list(map(float, y)); w = list(map(float, w)); blocks = [[y[i], w[i], 1] for i in range(len(y))]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] < blocks[i + 1][0]:
            a, b = blocks[i], blocks[i + 1]
            blocks[i] = [(a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1]), a[1] + b[1], a[2] + b[2]]
            del blocks[i + 1]
            i = max(i - 1, 0)
        else:
            i += 1
    out = []
    for v, _, c in blocks:
        out += [v] * c
    return np.array(out)


def fit_conv(p, k=PRIOR_K):
    """Fourth-down conversion chance by yards to go.
    Each distance gets its own fourth-down rate, shrunk toward the third-down rate
    at the same distance with the weight of k attempts (empirical-Bayes style),
    then forced to fall as distance grows. Goal-to-go is its own table.
    Distances past the last bucket use the last bucket."""
    tabs = {}
    for g2g, top in [(0, 15), (1, 8)]:
        q = p[p.g2g == g2g]
        rows = []
        for t in range(1, top + 1):
            sel = (q.ydstogo == t) if t < top else (q.ydstogo >= t)
            a4 = q[sel & (q.is4 == 1)]; a3 = q[sel & (q.is4 == 0)]
            r3 = a3.conv.mean()
            est = (a4.conv.sum() + k * r3) / (len(a4) + k)
            rows.append((est, len(a4) + k))
        y, w = zip(*rows)
        tabs[g2g] = _iso_decreasing(y, w)
    return tabs


def pred_conv(cm, ytg, g2g):
    ytg = np.asarray(ytg, int); g2g = np.asarray(g2g, int)
    a = cm[0][np.clip(ytg, 1, len(cm[0])) - 1]
    b = cm[1][np.clip(ytg, 1, len(cm[1])) - 1]
    return np.where(g2g == 1, b, a)


def fg_plays(d):
    f = d[(d.play_type == "field_goal") & (d.qtr <= 5)].copy()
    f["dist"] = f.yardline_100 + 18
    f["make"] = (f.field_goal_result == "made").astype(int)
    return f


def fit_fg(f):
    """Logistic regression of make on kick distance (linear in distance)."""
    return LogisticRegression(C=1e6, max_iter=2000).fit(f[["dist"]].values, f.make.values)


def pred_fg(fm, yl):
    dist = np.asarray(yl, float) + 18
    p = fm.predict_proba(dist.reshape(-1, 1))[:, 1]
    return np.where(np.asarray(yl) <= MAX_FG_YL, p, 0.0)


def punt_plays(d):
    p = d[(d.down == 4) & (d.play_type == "punt") & (d.qtr <= 4)].copy()
    p = p[(p.nx_posteam != p.posteam) & (p.nx_qtr == p.qtr) & p.nx_yardline_100.notna()]
    p["opp_yl"] = p.nx_yardline_100
    return p


def fit_punt(p):
    """Opponent's starting yardline_100 after a punt, by punt spot.
    Mean opponent start in 5-yard bands of the punt spot (bands with 50+ punts),
    joined by straight lines through the band midpoints. Outside the range the
    end values are held (punts from inside the opponent's 35 almost never happen)."""
    b = (p.yardline_100 // 5) * 5
    t = p.groupby(b).opp_yl.agg(["mean", "size"])
    t = t[t["size"] >= 50]
    return (t.index.values + 2.0, t["mean"].values)


def pred_punt(c, yl):
    x, y = c
    return np.interp(np.asarray(yl, float), x, y)


def conv_extra(p):
    """Mean yards gained beyond the line to gain on fourth-down conversions (not goal to go)."""
    s = p[(p.is4 == 1) & (p.conv == 1) & (p.g2g == 0)]
    return float((s.yards_gained - s.ydstogo).clip(lower=0).mean())


def kickoff_spot(d):
    """Mean opponent start after a made FG or TD under current kickoff rules (2024-25)."""
    s = d[(d.season >= 2024) & (d.down == 4) & (d.field_goal_result == "made") & (d.nx_posteam != d.posteam)]
    return float(s.nx_yardline_100.mean())


def fit_inputs(d, gp=None, fg=None, pp=None):
    gp = go_plays(d) if gp is None else gp
    fg = fg_plays(d) if fg is None else fg
    pp = punt_plays(d) if pp is None else pp
    return {"conv": fit_conv(gp), "fg": fit_fg(fg), "punt": fit_punt(pp), "extra": conv_extra(gp)}


# ------------------------------------------------------------ action values
def state_values(m, inp, ko, yl, ytg, ctx):
    """WP of every end state, for arrays of (yl, ytg) paired row-wise with context columns."""
    sd, gsr = ctx.sd.values, ctx.gsr.values
    tu, tt, hm, r2 = ctx.to_us.values, ctx.to_them.values, ctx.home.values, ctx.rec2h.values
    yl = np.asarray(yl, float); ytg = np.asarray(ytg, float)
    g2g = ytg >= yl
    # go, success
    new_yl = np.maximum(yl - ytg - inp["extra"], 1)
    ws_drive = wp_offense(m, sd, gsr - ELAPSED["go_success"], new_yl, np.minimum(10, new_yl), tu, tt, hm, r2)
    ws_td = wp_defense(m, sd + TD_POINTS, gsr - ELAPSED["go_success"], np.full_like(yl, ko), tu, tt, hm, r2)
    ws = np.where(g2g, ws_td, ws_drive)
    # go, fail: opponent takes over at the spot
    wf = wp_defense(m, sd, gsr - ELAPSED["go_fail"], 100 - yl, tu, tt, hm, r2)
    # field goal
    wm = wp_defense(m, sd + 3, gsr - ELAPSED["fg"], np.full_like(yl, ko), tu, tt, hm, r2)
    miss_spot = np.where(yl + 8 <= 20, 80, 100 - (yl + 8))
    wx = wp_defense(m, sd, gsr - ELAPSED["fg"], miss_spot, tu, tt, hm, r2)
    # punt
    wpunt = wp_defense(m, sd, gsr - ELAPSED["punt"], pred_punt(inp["punt"], yl), tu, tt, hm, r2)
    return ws, wf, wm, wx, wpunt


def action_wp(inp, yl, ytg, sv, haircut=0.0):
    ws, wf, wm, wx, wpunt = sv
    pc = np.clip(pred_conv(inp["conv"], ytg, (np.asarray(ytg) >= np.asarray(yl)).astype(int)) - haircut, 0, 1)
    pf = pred_fg(inp["fg"], yl)
    go = pc * ws + (1 - pc) * wf
    fg = np.where(np.asarray(yl) <= MAX_FG_YL, pf * wm + (1 - pf) * wx, np.nan)
    return go, fg, wpunt, pc, pf


ACTIONS = np.array(["GO", "FG", "PUNT"])


def best(go, fg, punt):
    a = np.c_[go, np.nan_to_num(fg, nan=-np.inf), punt]
    i = a.argmax(1)
    s = np.sort(a, 1)
    return ACTIONS[i], s[:, -1] - s[:, -2]


# ------------------------------------------------------------ legacy chart
LEG_COLS = [(1, 1), (2, 2), (3, 4), (5, 6), (7, 10), (11, 99)]
LEG_ROWS = [  # (lo, hi) on yardline_100, then the six recommendations
    ((1, 5), "GO FG FG FG FG FG"), ((6, 15), "GO FG FG FG FG FG"), ((16, 25), "GO FG FG FG FG FG"),
    ((26, 35), "GO FG FG FG FG FG"), ((36, 45), "FG FG PUNT PUNT PUNT PUNT"),
    ((46, 55), "GO PUNT PUNT PUNT PUNT PUNT"), ((56, 69), "PUNT PUNT PUNT PUNT PUNT PUNT"),
    ((70, 79), "PUNT PUNT PUNT PUNT PUNT PUNT"), ((80, 89), "PUNT PUNT PUNT PUNT PUNT PUNT"),
    ((90, 99), "PUNT PUNT PUNT PUNT PUNT PUNT")]
# Note: "Own 40-49" is yardline_100 60-51 on the legacy sheet but midfield is 46-55, so
# 56-60 has no row on the legacy sheet. Those snaps take the "Own 40-49" row (all PUNT),
# which is how the sheet reads in practice. "Own 1-9" (yl 91-99) and "Own 10-19" (81-90)
# are both all PUNT, so the exact cut between them does not matter.


def legacy(yl, ytg):
    yl = np.asarray(yl); ytg = np.asarray(ytg)
    out = np.empty(len(yl), dtype=object)
    for (lo, hi), recs in LEG_ROWS:
        r = recs.split()
        for (clo, chi), rec in zip(LEG_COLS, r):
            mk = (yl >= lo) & (yl <= hi) & (ytg >= clo) & (ytg <= chi)
            out[mk] = rec
    return out


# ------------------------------------------------------------ chart grid
YTG_MAX = 15


def contexts(d, n):
    """Real neutral fourth-down game contexts: quarters 1-3, score within 8."""
    f = d[(d.down == 4) & (d.qtr <= 3) & (d.score_differential.abs() <= 8)]
    f = f.sample(n=n, random_state=SEED)
    return pd.DataFrame({"sd": f.score_differential.values, "gsr": f.game_seconds_remaining.values,
                         "to_us": f.posteam_timeouts_remaining.values, "to_them": f.defteam_timeouts_remaining.values,
                         "home": f.home.values, "rec2h": f.rec2h.values})


def grid_states(m, inp, ko, ctx):
    cells = [(yl, t) for yl in range(1, 100) for t in range(1, YTG_MAX + 1) if t <= yl]
    cy = np.array([c[0] for c in cells]); ct = np.array([c[1] for c in cells])
    n = len(ctx)
    yl = np.repeat(cy, n); ytg = np.repeat(ct, n)
    big = pd.concat([ctx] * len(cells), ignore_index=True)
    sv = state_values(m, inp, ko, yl, ytg, big)
    sv = [v.reshape(len(cells), n).mean(1) for v in sv]   # actions are linear in the state WPs
    return cy, ct, sv


def grid_table(inp, cy, ct, sv, haircut=0.0):
    go, fg, punt, pc, pf = action_wp(inp, cy, ct, sv, haircut)
    rec, mar = best(go, fg, punt)
    return pd.DataFrame({"yardline_100": cy, "ydstogo": ct, "p_conv": pc, "p_fg": pf,
                         "wp_go_success": sv[0], "wp_go_fail": sv[1], "wp_fg_make": sv[2], "wp_fg_miss": sv[3],
                         "wp_punt": sv[4], "ev_go": go, "ev_fg": fg, "ev_punt": punt, "rec": rec, "margin": mar,
                         "legacy": legacy(cy, ct)})


# ------------------------------------------------------------ main
def main():
    t0 = time.time()
    d = prep(load())
    log(f"rows {len(d):,}, fourth downs {(d.down == 4).sum():,}  ({time.time() - t0:.0f}s)")

    m, wpval = fit_wp(d)
    log("WP surrogate holdout:", wpval)

    gp, fgp, pp = go_plays(d), fg_plays(d), punt_plays(d)
    inp = fit_inputs(d, gp, fgp, pp)
    ko = kickoff_spot(d)
    log(f"conv extra yards {inp['extra']:.2f}, kickoff spot {ko:.1f}")

    # ---- input tables (for the workbook and README)
    t3 = gp[gp.is4 == 0]; t4 = gp[gp.is4 == 1]
    rows = []
    for k in range(1, YTG_MAX + 1):
        a4 = t4[(t4.ydstogo == k) & (t4.g2g == 0)]; a3 = t3[(t3.ydstogo == k) & (t3.g2g == 0)]
        rows.append({"ydstogo": k, "n_4th_attempts": len(a4), "rate_4th_raw": a4.conv.mean(),
                     "n_3rd_plays": len(a3), "rate_3rd_raw": a3.conv.mean(),
                     "p_conv_model": float(pred_conv(inp["conv"], [k], [0])[0]),
                     "p_conv_model_goal_to_go": float(pred_conv(inp["conv"], [k], [1])[0])})
    conv_tab = pd.DataFrame(rows)
    conv_tab.to_csv(os.path.join(OUT, "conversion_rates.csv"), index=False)

    fgp["band"] = (fgp.dist // 5) * 5
    fg_tab = fgp.groupby("band").agg(n=("make", "size"), make_rate_raw=("make", "mean")).reset_index()
    mid = (fg_tab.band + 2).values.astype(float)
    fg_tab["make_model_mid"] = inp["fg"].predict_proba(mid.reshape(-1, 1))[:, 1]
    fg_tab.to_csv(os.path.join(OUT, "fg_make_rates.csv"), index=False)

    pp["band"] = (pp.yardline_100 // 5) * 5
    punt_tab = pp.groupby("band").agg(n=("opp_yl", "size"), opp_start_mean=("opp_yl", "mean")).reset_index()
    punt_tab["opp_start_model_mid"] = pred_punt(inp["punt"], punt_tab.band + 2)
    punt_tab["net_yards_model_mid"] = (punt_tab.band + 2) - (100 - punt_tab.opp_start_model_mid)
    punt_tab.to_csv(os.path.join(OUT, "punt_outcomes.csv"), index=False)

    # ---- check the state construction against what actually happened next
    f4 = d[(d.down == 4) & (d.qtr <= 3) & (d.nx_qtr == d.qtr) & d.nx_posteam.notna()].copy()
    cx = pd.DataFrame({"sd": f4.score_differential.values, "gsr": f4.game_seconds_remaining.values,
                       "to_us": f4.posteam_timeouts_remaining.values, "to_them": f4.defteam_timeouts_remaining.values,
                       "home": f4.home.values, "rec2h": f4.rec2h.values})
    sv4 = state_values(m, inp, ko, f4.yardline_100.values, f4.ydstogo.values, cx)
    d_next_wp = d.groupby("game_id").wp.shift(-1).loc[f4.index]
    f4["next_wp_us"] = np.where(f4.nx_posteam == f4.posteam, d_next_wp, 1 - d_next_wp)
    chk = {}
    mk = (f4.play_type == "punt") & (f4.nx_posteam != f4.posteam)
    chk["punt_model_vs_actual_next_wp"] = [float(sv4[4][mk.values].mean()), float(f4.next_wp_us[mk].mean()), int(mk.sum())]
    mk = (f4.field_goal_result == "made")
    chk["fg_make_model_vs_actual_next_wp"] = [float(sv4[2][mk.values].mean()), float(f4.next_wp_us[mk].mean()), int(mk.sum())]
    mk = f4.play_type.isin(["pass", "run"]) & (f4.fourth_down_failed == 1) & (f4.nx_posteam != f4.posteam)
    chk["go_fail_model_vs_actual_next_wp"] = [float(sv4[1][mk.values].mean()), float(f4.next_wp_us[mk].mean()), int(mk.sum())]
    mk = f4.play_type.isin(["pass", "run"]) & (f4.fourth_down_converted == 1) & (f4.touchdown == 0) & (f4.nx_posteam == f4.posteam)
    chk["go_success_model_vs_actual_next_wp"] = [float(sv4[0][mk.values].mean()), float(f4.next_wp_us[mk].mean()), int(mk.sum())]
    log("state checks [model, actual, n]:", chk)

    # ---- chart grid, neutral contexts
    ctx = contexts(d, N_CONTEXTS)
    cy, ct, sv = grid_states(m, inp, ko, ctx)
    grid = grid_table(inp, cy, ct, sv)
    grid_h = grid_table(inp, cy, ct, sv, haircut=SELECTION_HAIRCUT)
    grid["rec_haircut"] = grid_h.rec.values
    for k in (0, 200):
        ik = dict(inp); ik["conv"] = fit_conv(gp, k)
        grid[f"rec_k{k}"] = grid_table(ik, cy, ct, sv).rec.values
    log(f"grid built ({time.time() - t0:.0f}s)")

    # ---- bootstrap the inputs over games (WP model held fixed)
    games = d.game_id.unique()
    rng = np.random.default_rng(SEED)
    gp_g = {k: v for k, v in gp.groupby("game_id")}
    fg_g = {k: v for k, v in fgp.groupby("game_id")}
    pp_g = {k: v for k, v in pp.groupby("game_id")}
    boot_recs = []
    boot_inputs = []
    ctx_b = ctx.iloc[:50]
    for b in range(N_BOOT):
        s = rng.choice(games, len(games), replace=True)
        gb = pd.concat([gp_g[g] for g in s if g in gp_g])
        fb = pd.concat([fg_g[g] for g in s if g in fg_g])
        pb = pd.concat([pp_g[g] for g in s if g in pp_g])
        ib = fit_inputs(None, gb, fb, pb)
        _, _, svb = grid_states(m, ib, ko, ctx_b)
        gb_tab = grid_table(ib, cy, ct, svb)
        boot_recs.append(np.asarray(gb_tab.rec, dtype=str))
        boot_inputs.append(ib)
    boot_recs = np.array(boot_recs)
    if N_BOOT:
        grid["boot_agree"] = (boot_recs.astype(str) == np.asarray(grid.rec, dtype=str)[None, :]).mean(0)
    else:
        grid["boot_agree"] = np.nan
    log(f"bootstrap done ({time.time() - t0:.0f}s)")

    # ---- coach chart buckets
    grid["row"] = grid.yardline_100.map(chart_row)
    grid["col"] = grid.ydstogo.map(chart_col)
    # sample sizes: real fourth downs and go attempts in each cell
    f_all = d[(d.down == 4) & (d.qtr <= 4)]
    cnt = f_all.groupby(["yardline_100", "ydstogo"]).size()
    gcnt = f_all[f_all.play_type.isin(["pass", "run"])].groupby(["yardline_100", "ydstogo"]).size()
    grid["n_4th_downs"] = [int(cnt.get((a, b), 0)) for a, b in zip(grid.yardline_100, grid.ydstogo)]
    grid["n_go_attempts"] = [int(gcnt.get((a, b), 0)) for a, b in zip(grid.yardline_100, grid.ydstogo)]
    ep_agree = ep_crosscheck(d, inp, ko, grid)
    log("EP cross-check:", ep_agree)
    alt = grid[["rec_haircut", "rec_k0", "rec_k200", "rec_ep"]].values
    grid["n_alt_flips"] = (alt.astype(str) != np.asarray(grid.rec, dtype=str)[:, None]).sum(1)
    grid["fragile"] = (grid.n_alt_flips > 0) | (grid.boot_agree < 0.8)
    grid.to_csv(os.path.join(OUT, "grid_by_yard.csv"), index=False)

    chart = bucket_chart(grid)
    chart.to_csv(os.path.join(OUT, "chart_buckets.csv"), index=False)

    # ---- legacy cost
    cost = legacy_cost(d, m, inp, ko, chart, boot_inputs)
    log("cost:", json.dumps(cost["summary"], indent=1))

    summary = {
        "rows": int(len(d)), "fourth_downs": int((d.down == 4).sum()),
        "seasons": sorted(int(s) for s in d.season.dropna().unique()),
        "wp_model": wpval, "conv_extra_yards": inp["extra"], "kickoff_spot": ko,
        "punt_curve": [list(map(float, inp["punt"][0])), list(map(float, inp["punt"][1]))],
        "conv_table": [list(map(float, inp["conv"][0])), list(map(float, inp["conv"][1]))],
        "fg_coef": [float(inp["fg"].intercept_[0]), float(inp["fg"].coef_[0][0])], "prior_k": PRIOR_K,
        "state_checks": chk, "n_contexts": N_CONTEXTS, "n_boot": N_BOOT,
        "close_call": CLOSE_CALL, "haircut": SELECTION_HAIRCUT,
        "grid_disagree_with_legacy_share": float((grid.rec != grid.legacy).mean()),
        "cost": cost["summary"], "ep_crosscheck": ep_agree,
    }
    with open(os.path.join(OUT, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1, default=float)
    log(f"done ({time.time() - t0:.0f}s)")


# chart rows: 5-yard bands of field position, from own goal to opponent goal
ROWS = [(96, 99, "Own 1-4"), (91, 95, "Own 5-9"), (86, 90, "Own 10-14"), (81, 85, "Own 15-19"),
        (76, 80, "Own 20-24"), (71, 75, "Own 25-29"), (66, 70, "Own 30-34"), (61, 65, "Own 35-39"),
        (56, 60, "Own 40-44"), (51, 55, "Own 45-49"), (46, 50, "Opp 50-46"), (41, 45, "Opp 45-41"),
        (36, 40, "Opp 40-36"), (31, 35, "Opp 35-31"), (26, 30, "Opp 30-26"), (21, 25, "Opp 25-21"),
        (16, 20, "Opp 20-16"), (11, 15, "Opp 15-11"), (6, 10, "Opp 10-6"), (1, 5, "Opp 5-1")]
COLS = [(1, 1, "1"), (2, 2, "2"), (3, 3, "3"), (4, 4, "4"), (5, 5, "5"), (6, 7, "6-7"), (8, 10, "8-10"), (11, 15, "11+")]


def chart_row(yl):
    for lo, hi, lab in ROWS:
        if lo <= yl <= hi:
            return lab


def chart_col(t):
    for lo, hi, lab in COLS:
        if lo <= t <= hi:
            return lab


def bucket_chart(grid):
    """One call per chart cell: the action that is best at the most yard-by-yard
    states in the cell, weighted by how often teams actually face each state.
    Close call if the weighted mean edge is under CLOSE_CALL, the cell is split
    (under 75% one way), the call holds in under 80% of bootstrap refits, or it
    flips when go rates are cut by 5 points."""
    out = []
    for lo, hi, rl in ROWS:
        for clo, chi, cl in COLS:
            g = grid[(grid.yardline_100.between(lo, hi)) & (grid.ydstogo.between(clo, chi))]
            if g.empty:
                out.append({"row": rl, "col": cl, "rec": "", "valid": False})
                continue
            w = g.n_4th_downs.values + 1.0     # +1 so unseen states still count a little
            share = {a: float(w[g.rec.values == a].sum() / w.sum()) for a in ACTIONS}
            rec = max(share, key=share.get)
            ev = {a: float(np.average(np.nan_to_num(g["ev_" + a.lower()].values, nan=-9), weights=w)) for a in ACTIONS}
            srt = sorted(ev.values())
            gap = srt[-1] - srt[-2]
            leg = pd.Series(g.legacy.values).mode()[0]
            rh = pd.Series(g.rec_haircut.values).mode()[0]
            ba = float(np.average(g.boot_agree.values, weights=w)) if g.boot_agree.notna().all() else 1.0
            out.append({"row": rl, "col": cl, "yl_lo": lo, "yl_hi": hi, "ytg_lo": clo, "ytg_hi": chi,
                        "rec": rec, "share": share[rec], "gap_wp": gap,
                        # close call: small edge, split cell, unstable in the bootstrap, or flips if go rates are 5 pts lower
                        "close": bool(gap < CLOSE_CALL or share[rec] < 0.75 or ba < 0.8 or rh != rec),
                        "ev_go": ev["GO"], "ev_fg": ev["FG"], "ev_punt": ev["PUNT"],
                        "rec_haircut": pd.Series(g.rec_haircut.values).mode()[0],
                        "rec_k0": pd.Series(g.rec_k0.values).mode()[0], "rec_k200": pd.Series(g.rec_k200.values).mode()[0],
                        "rec_ep": pd.Series(g.rec_ep.values).mode()[0],
                        "fragile_share": float(np.average(g.fragile.values, weights=w)),
                        "boot_agree": float(np.average(g.boot_agree.values, weights=w)) if g.boot_agree.notna().all() else np.nan,
                        "legacy": leg, "n_4th_downs": int(g.n_4th_downs.sum()),
                        "n_go_attempts": int(g.n_go_attempts.sum()), "valid": True})
    return pd.DataFrame(out)


def chart_lookup(chart, yl, ytg):
    rl = pd.Series(yl).map(chart_row).values
    cl = pd.Series(ytg).clip(upper=15).map(chart_col).values
    key = dict(zip(zip(chart.row, chart.col), chart.rec))
    return np.array([key.get((a, b), "") for a, b in zip(rl, cl)])


def legacy_cost(d, m, inp, ko, chart, boot_inputs):
    """Value of switching from the legacy chart to the new chart, play by play.

    Framing: take every fourth down the league actually faced in 2022-2025 that a
    chart is meant to govern (quarters 1-4, not inside the last two minutes of
    either half, score within 16). At each one, compute the WP of the legacy
    call and the WP of the new chart's call at that exact game state, using the
    same inputs. A team that followed the legacy chart gives up the difference.
    Sum per team-game and scale to a 17-game season."""
    f = d[(d.down == 4) & (d.qtr <= 4) & (d.half_sec > 120) & (d.score_differential.abs() <= 16)
          & ~d.play_type.isin(["qb_kneel"])].copy()
    f = f[f.ydstogo <= f.yardline_100]
    cx = pd.DataFrame({"sd": f.score_differential.values, "gsr": f.game_seconds_remaining.values,
                       "to_us": f.posteam_timeouts_remaining.values, "to_them": f.defteam_timeouts_remaining.values,
                       "home": f.home.values, "rec2h": f.rec2h.values})
    yl, ytg = f.yardline_100.values, f.ydstogo.values
    sv = state_values(m, inp, ko, yl, ytg, cx)
    team_games = d.groupby(["game_id", "posteam"]).ngroups
    leg = legacy(yl, np.minimum(ytg, 99))
    new = chart_lookup(chart, yl, ytg)

    def pick(go, fg, punt, rec):
        fg = np.nan_to_num(fg, nan=-np.inf)
        return np.select([rec == "GO", rec == "FG", rec == "PUNT"], [go, fg, punt])

    def run(i, haircut=0.0, new_rec=None):
        svi = sv if i is inp else state_values(m, i, ko, yl, ytg, cx)
        go, fg, punt, pc, pf = action_wp(i, yl, ytg, svi, haircut)
        nr = new if new_rec is None else new_rec
        delta = pick(go, fg, punt, nr) - pick(go, fg, punt, leg)
        opt, _ = best(go, fg, punt)
        delta_opt = pick(go, fg, punt, opt) - pick(go, fg, punt, leg)
        return delta, delta_opt, go, fg, punt, pc, pf

    delta, delta_opt, go, fg, punt, pc, pf = run(inp)
    per_season = lambda x: float(x.sum() / team_games * 17)
    base = per_season(delta)
    boot = np.array([per_season(run(i)[0]) for i in boot_inputs]) if boot_inputs else np.array([base])
    hair = per_season(run(inp, SELECTION_HAIRCUT)[0])
    # Only count changes where the new chart's edge is clear (not a close call)
    close_key = dict(zip(zip(chart.row, chart.col), chart.close))
    rl = pd.Series(yl).map(chart_row).values; cl = pd.Series(ytg).clip(upper=15).map(chart_col).values
    is_close = np.array([close_key.get((a, b), True) for a, b in zip(rl, cl)])
    clear_only = per_season(np.where(is_close, 0, delta))

    f_out = f[["season", "game_id", "play_id", "posteam", "qtr", "game_seconds_remaining", "score_differential",
               "yardline_100", "ydstogo", "play_type"]].copy()
    f_out["p_conv"] = pc; f_out["p_fg"] = pf
    for k, v in zip(["wp_go_success", "wp_go_fail", "wp_fg_make", "wp_fg_miss", "wp_punt"], sv):
        f_out[k] = v
    f_out["ev_go"] = go; f_out["ev_fg"] = fg; f_out["ev_punt"] = punt
    f_out["legacy"] = leg; f_out["new_chart"] = new; f_out["delta_wp"] = delta
    act = f.play_type.map({"pass": "GO", "run": "GO", "field_goal": "FG", "punt": "PUNT"}).values
    f_out["actual"] = act
    f_out.to_csv(os.path.join(OUT, "legacy_cost_by_play.csv"), index=False)

    # where the cost comes from
    f_out["leg_new"] = f_out.legacy + " -> " + f_out.new_chart
    by_switch = (f_out[f_out.legacy != f_out.new_chart].groupby("leg_new")
                 .agg(n=("delta_wp", "size"), wp_total=("delta_wp", "sum")).reset_index())
    by_switch["per_team_season"] = by_switch.wp_total / team_games * 17
    by_switch["n_per_team_season"] = by_switch.n / team_games * 17
    by_switch.to_csv(os.path.join(OUT, "legacy_cost_by_switch.csv"), index=False)
    dd = pick(go, fg, punt, new) - pick(go, fg, punt, act)
    actual_vs_new = per_season(np.where(np.isfinite(dd), dd, 0))
    differ = per_season((leg != new).astype(float))

    summary = {
        "framing": "WP gained per 17-game season by following the new chart instead of the legacy chart, "
                   "at the league's real 2022-2025 fourth downs (Q1-Q4, outside the last 2:00 of each half, score within 16)",
        "n_plays": int(len(f)), "team_games": int(team_games),
        "decisions_per_season": per_season(np.ones(len(f))),
        "decisions_that_differ_per_season": differ,
        "base_wins_per_season": base,
        "boot_p05": float(np.percentile(boot, 5)), "boot_p95": float(np.percentile(boot, 95)),
        "haircut_5pts": hair, "clear_cells_only": clear_only,
        "play_level_optimum_vs_legacy": per_season(delta_opt),
        "league_actual_vs_new_chart": actual_vs_new,
        "by_switch": by_switch.sort_values("wp_total", ascending=False).to_dict("records"),
    }
    lo = min(summary["boot_p05"], hair, clear_only)
    hi = max(summary["boot_p95"], base)
    summary["range_low"] = lo; summary["range_high"] = hi
    return {"summary": summary}


def ep_crosscheck(d, inp, ko, grid):
    """Same action values with expected points instead of WP, for neutral states.
    EP of first and ten by yardline from a smooth fit to nflverse `ep`."""
    t = d[(d.down == 1) & (d.ydstogo == np.minimum(10, d.yardline_100)) & (d.qtr <= 3)]
    epy = t.groupby("yardline_100").ep.mean().reindex(range(1, 100)).interpolate().bfill().ffill()
    c = np.polyfit(epy.index, epy.values, 3)
    ep = lambda yl: np.polyval(c, np.clip(yl, 1, 99))
    ep_ko = ep(ko)
    yl, ytg = grid.yardline_100.values.astype(float), grid.ydstogo.values.astype(float)
    g2g = ytg >= yl
    new_yl = np.maximum(yl - ytg - inp["extra"], 1)
    es = np.where(g2g, TD_POINTS - ep_ko, ep(new_yl))
    ef = -ep(100 - yl)
    em = 3 - ep_ko
    miss = np.where(yl + 8 <= 20, 80, 100 - (yl + 8))
    ex = -ep(miss)
    ept = -ep(pred_punt(inp["punt"], yl))
    pc = grid.p_conv.values; pf = grid.p_fg.values
    go = pc * es + (1 - pc) * ef
    fg = np.where(yl <= MAX_FG_YL, pf * em + (1 - pf) * ex, np.nan)
    rec, _ = best(go, fg, ept)
    grid["rec_ep"] = rec
    return {"agree_share_all_cells": float((rec == grid.rec.values).mean()),
            "agree_share_weighted": float(np.average(rec == grid.rec.values, weights=grid.n_4th_downs + 1))}


if __name__ == "__main__":
    main()

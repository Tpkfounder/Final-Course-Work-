"""NFL draft pick value: pick-value curve, trade valuation, discounting, break-even.

Run:  python fetch_data.py   (once; builds data/raw/historical_draft_outcomes.csv)
      python analysis.py     (about 30 seconds; writes data/processed/ and outputs/)
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq, curve_fit

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw" / "historical_draft_outcomes.csv"
PROC = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
PROC.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

SEED = 9
N_BOOT = 2000
MAX_PICK = 256           # modern 7-round draft; 11 comp picks beyond 256 dropped
BASE_R = 0.25            # discount rate for 2027 picks (see README)

# Scenario picks
HOLD = 15
DOWN_NOW, DOWN_FUT = 26, 55          # Offer 1: receive #26 + 2027 R2 (~#55)
UP_GET, UP_NOW, UP_FUT = 9, 79, 115  # Offer 2: receive #9; give #15, #79, 2027 R4 (~#115)

# Jimmy Johnson chart, only the slots used here (public chart; for counterparty pricing only)
JJ = {9: 1350, 15: 1050, 26: 700, 55: 350, 79: 195, 115: 64,
      87: 155, 47: 430, 120: 54}

log_lines = []
def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    log_lines.append(s)


# ---------------------------------------------------------------- data
def load():
    df = pd.read_csv(RAW)
    # 514 rows have blank AV/games: every one has 0 seasons started -> never played -> AV 0
    assert (df.loc[df.weighted_career_av.isna(), "career_seasons_started"] == 0).all()
    df["av"] = df.weighted_career_av.fillna(0.0)
    return df


def stretched(p, a, b, c):
    """V(p) = a * exp(-b * (p-1)^c): stretched-exponential decay in pick number."""
    return a * np.exp(-b * np.power(p - 1.0, c))


def per_pick(d, col="av"):
    g = d[d.pick <= MAX_PICK].groupby("pick")[col].agg(["mean", "count"]).reset_index()
    return g


def fit(g, form=stretched, p0=(65, 0.07, 0.66)):
    pr, _ = curve_fit(form, g.pick.values.astype(float), g["mean"].values,
                      p0=p0, sigma=1 / np.sqrt(g["count"].values), maxfev=20000)
    return pr


def options(V, r, fut_down=DOWN_FUT, fut_up=UP_FUT):
    hold = V(HOLD)
    down = V(DOWN_NOW) + V(fut_down) / (1 + r)
    up_cost = V(HOLD) + V(UP_NOW) + V(fut_up) / (1 + r)
    return {"hold": hold, "down_received": down, "down_surplus": down - hold,
            "up_received": V(UP_GET), "up_given": up_cost,
            "up_surplus": V(UP_GET) - up_cost}


def main():
    df = load()
    mature = df[df.career_maturity == "mature"]
    log(f"Rows {len(df)}; mature (2000-2015) {len(mature)}; partial (2016-2020) {len(df)-len(mature)}")
    log(f"Blank AV rows set to 0 (never played): {df.weighted_career_av.isna().sum()}")

    # ---------------------------------------------------- curve fitting
    g = per_pick(mature)
    forms = {
        "exponential + floor": (lambda p, a, b, d: a * np.exp(-b * (p - 1)) + d, (50, 0.02, 5)),
        "stretched exponential": (stretched, (65, 0.07, 0.66)),
        "stretched exp + floor": (lambda p, a, b, c, d: stretched(p, a, b, c) + d, (65, 0.07, 0.66, 1)),
        "log-linear": (lambda p, a, b: a - b * np.log(p), (78, 13)),
        "power law": (lambda p, a, b: a * p ** (-b), (100, 0.4)),
    }
    rows = []
    for name, (f, p0) in forms.items():
        pr = fit(g, f, p0)
        yh = f(g.pick.values.astype(float), *pr)
        sse = float(np.sum(g["count"] * (g["mean"] - yh) ** 2))
        n = len(g)
        rows.append({"form": name, "params": len(pr), "weighted_SSE": round(sse, 0),
                     "AIC": round(n * np.log(sse / n) + 2 * len(pr), 1),
                     **{f"V{q}": round(float(f(q, *pr)), 2) for q in (1, 9, 15, 26, 55, 79, 115)}})
    form_tbl = pd.DataFrame(rows).sort_values("AIC")
    form_tbl.to_csv(PROC / "curve_form_comparison.csv", index=False)
    log("\nCurve forms (mature classes):\n" + form_tbl.to_string(index=False))

    a, b, c = fit(g)
    V = lambda p: float(stretched(p, a, b, c))
    log(f"\nChosen: stretched exponential a={a:.4f} b={b:.5f} c={c:.4f}")

    # non-parametric check: 11-pick centred moving average of raw means
    g["ma11"] = g["mean"].rolling(11, center=True, min_periods=6).mean()
    g["fitted"] = stretched(g.pick.astype(float), a, b, c)
    curve = g.rename(columns={"mean": "raw_mean_av", "count": "n_players"})
    curve.to_csv(PROC / "pick_value_curve.csv", index=False)

    picks = [9, 15, 26, 55, 79, 115]
    val = pd.DataFrame({"pick": picks,
                        "curve_AV": [V(p) for p in picks],
                        "moving_avg_AV": [float(g.set_index("pick").ma11[p]) for p in picks],
                        "JJ_points": [JJ[p] for p in picks]})
    val["curve_rel_15"] = val.curve_AV / V(15)
    val["JJ_rel_15"] = val.JJ_points / JJ[15]
    val.to_csv(PROC / "pick_valuations.csv", index=False)
    log("\nPick values:\n" + val.round(3).to_string(index=False))

    # ---------------------------------------------------- options at base rate
    base = options(V, BASE_R)
    log(f"\nBase case r={BASE_R:.0%}: " + json.dumps({k: round(v, 2) for k, v in base.items()}))

    # JJ pricing of both offers (what counterparties likely see)
    jj = {"offer1_give": JJ[15], "offer1_get_undiscounted": JJ[26] + JJ[55],
          "offer1_get_one_round_lower": JJ[26] + JJ[87],
          "offer2_get": JJ[9], "offer2_give_undiscounted": JJ[15] + JJ[79] + JJ[115]}
    log("JJ pricing: " + json.dumps(jj))

    # ---------------------------------------------------- break-evens (Offer 1 = closer to hold)
    gap_now = V(HOLD) - V(DOWN_NOW)                     # what #26 loses vs #15 today
    be_r = V(DOWN_FUT) / gap_now - 1                    # r where down surplus = 0
    be_fut_share = gap_now / V(DOWN_FUT)                # share of a #55 needed
    be_slot = brentq(lambda p: V(p) / (1 + BASE_R) - gap_now, 56, 2000)  # slot at r=base
    be_hold_premium = base["down_received"] / V(HOLD) - 1   # how much better than avg #15 the player must be
    # equivalent pick for that premium
    be_equiv_pick = brentq(lambda p: V(p) - base["down_received"], 1.0001, 15)
    # Offer 2: value #9 player must deliver
    up_need = base["up_given"]
    up_need_prem = up_need / V(UP_GET) - 1
    be = {"gap_15_minus_26": gap_now, "breakeven_discount_rate": be_r,
          "breakeven_share_of_avg_55": be_fut_share, "breakeven_2027_slot_at_base_r": be_slot,
          "hold_player_premium_needed": be_hold_premium,
          "hold_player_must_play_like_pick": be_equiv_pick,
          "offer2_value_needed_at_9": up_need, "offer2_premium_needed_at_9": up_need_prem,
          "offer2_premium_needed_if_future_free": (V(HOLD) + V(UP_NOW)) / V(UP_GET) - 1}
    log("\nBreak-evens: " + json.dumps({k: round(v, 3) for k, v in be.items()}))

    # ---------------------------------------------------- sensitivity grids
    rates = [0, .10, .25, .50, 1.0, 2.0]
    sens_r = pd.DataFrame([{"discount_rate": r, **{k: options(V, r)[k] for k in ("down_surplus", "up_surplus")}}
                           for r in rates])
    sens_r.to_csv(PROC / "sensitivity_discount_rate.csv", index=False)
    slots = [40, 45, 50, 55, 60, 64]
    sens_slot = pd.DataFrame([{"slot_2027_R2": s, "down_surplus": options(V, BASE_R, fut_down=s)["down_surplus"]}
                              for s in slots])
    sens_slot.to_csv(PROC / "sensitivity_2027_slot.csv", index=False)
    log("\nDiscount-rate grid:\n" + sens_r.round(2).to_string(index=False))
    log("2027 slot grid:\n" + sens_slot.round(2).to_string(index=False))

    # ---------------------------------------------------- proxy / method robustness
    def surpluses_from(gg, label):
        pr = fit(gg)
        VV = lambda p: float(stretched(p, *pr))
        o = options(VV, BASE_R)
        return {"variant": label, "V15": VV(15), "V26_over_V15": VV(26) / VV(15), "V9_over_V15": VV(9) / VV(15),
                "down_surplus_pct_of_15": o["down_surplus"] / VV(15), "up_surplus_pct_of_15": o["up_surplus"] / VV(15)}

    rob = [surpluses_from(per_pick(mature), "Base: wAV, mature 2000-2015, stretched exp")]
    rob.append(surpluses_from(per_pick(df), "wAV, all 21 classes, unadjusted (biased low)"))
    adj = df.copy()
    cls_mean = adj.groupby("season").av.transform("mean")
    adj["av_adj"] = np.where(adj.career_maturity == "partial", adj.av * mature.av.mean() / cls_mean, adj.av)
    rob.append(surpluses_from(per_pick(adj, "av_adj"), "wAV, all classes, partial classes rescaled to mature mean"))
    cap = mature.copy(); cap["av_w"] = cap.av.clip(upper=cap.av.quantile(0.99))
    rob.append(surpluses_from(per_pick(cap, "av_w"), "wAV winsorized at 99th pct (mature)"))
    rob.append(surpluses_from(per_pick(mature, "career_seasons_started"), "Seasons started (mature)"))
    # moving-average (non-parametric) version
    MA = g.set_index("pick").ma11
    o = options(lambda p: float(MA[p]), BASE_R)
    rob.append({"variant": "11-pick moving average, no functional form", "V15": MA[15],
                "V26_over_V15": MA[26] / MA[15], "V9_over_V15": MA[9] / MA[15],
                "down_surplus_pct_of_15": o["down_surplus"] / MA[15], "up_surplus_pct_of_15": o["up_surplus"] / MA[15]})
    rob = pd.DataFrame(rob)
    rob.to_csv(PROC / "robustness_proxy_method.csv", index=False)
    log("\nRobustness (surplus as % of #15 value):\n" + rob.round(3).to_string(index=False))

    # ---------------------------------------------------- bootstrap by draft class
    rng = np.random.default_rng(SEED)
    seasons = mature.season.unique()
    by_season = {s: mature[mature.season == s] for s in seasons}
    bs = []
    for _ in range(N_BOOT):
        samp = pd.concat([by_season[s] for s in rng.choice(seasons, len(seasons), replace=True)])
        try:
            pr = fit(per_pick(samp))
        except RuntimeError:
            continue
        VV = lambda p, pr=pr: float(stretched(p, *pr))
        o = options(VV, BASE_R)
        bs.append({"down_surplus": o["down_surplus"], "up_surplus": o["up_surplus"],
                   "be_r": VV(DOWN_FUT) / (VV(HOLD) - VV(DOWN_NOW)) - 1})
    bs = pd.DataFrame(bs)
    bs.to_csv(PROC / "bootstrap_draws.csv", index=False)
    boot = {"n": len(bs),
            "down_p05": bs.down_surplus.quantile(.05), "down_p50": bs.down_surplus.median(),
            "down_p95": bs.down_surplus.quantile(.95), "P_down_gt_0": (bs.down_surplus > 0).mean(),
            "up_p05": bs.up_surplus.quantile(.05), "up_p95": bs.up_surplus.quantile(.95),
            "P_up_gt_0": (bs.up_surplus > 0).mean(), "be_r_p05": bs.be_r.quantile(.05)}
    log("\nBootstrap: " + json.dumps({k: round(float(v), 3) for k, v in boot.items()}))

    # ---------------------------------------------------- hit rates and positional cuts
    def band(d, lo, hi):
        s = d[(d.pick >= lo) & (d.pick <= hi)]
        return {"n": len(s), "mean_av": s.av.mean(), "P_5plus_starts": (s.career_seasons_started >= 5).mean(),
                "P_probowl": (s.career_probowls > 0).mean(), "P_bust_av_lt_10": (s.av < 10).mean()}
    hits = pd.DataFrame([{"band": f"picks {lo}-{hi}", **band(mature, lo, hi)}
                         for lo, hi in [(6, 12), (12, 18), (22, 30), (45, 65), (70, 90), (105, 125)]])
    hits.to_csv(PROC / "hit_rates_by_band.csv", index=False)
    edge = mature[mature.position.isin(["DE", "OLB"])]
    qb = mature[mature.position == "QB"]
    pos = pd.DataFrame([
        {"group": "Edge (DE/OLB), picks 1-12", **band(edge, 1, 12)},
        {"group": "Edge (DE/OLB), picks 13-32", **band(edge, 13, 32)},
        {"group": "All positions, picks 1-12", **band(mature, 1, 12)},
        {"group": "All positions, picks 13-32", **band(mature, 13, 32)},
        {"group": "QB, picks 1-12", **band(qb, 1, 12)},
        {"group": "QB, picks 13-32", **band(qb, 13, 32)},
    ])
    pos["sd_av"] = [edge[(edge.pick <= 12)].av.std(), edge[(edge.pick.between(13, 32))].av.std(),
                    mature[mature.pick <= 12].av.std(), mature[mature.pick.between(13, 32)].av.std(),
                    qb[qb.pick <= 12].av.std(), qb[qb.pick.between(13, 32)].av.std()]
    pos.to_csv(PROC / "positional_cuts.csv", index=False)
    log("\nHit rates:\n" + hits.round(3).to_string(index=False))
    log("Positional:\n" + pos.round(2).to_string(index=False))

    summary = {"params": {"a": a, "b": b, "c": c}, "base_r": BASE_R, "values": {str(p): V(p) for p in picks},
               "base": base, "jj": jj, "breakeven": be, "bootstrap": {k: float(v) for k, v in boot.items()},
               "n_mature_players": int(len(mature[mature.pick <= MAX_PICK]))}
    (PROC / "summary.json").write_text(json.dumps(summary, indent=2))
    (OUT / "run_log.txt").write_text("\n".join(log_lines))

    # ---------------------------------------------------- chart
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    ax.scatter(g.pick, g["mean"], s=6, color="#b0b0b0", label="Raw mean wAV by pick (2000-2015)")
    xs = np.arange(1, MAX_PICK + 1)
    ax.plot(xs, stretched(xs, a, b, c), color="#1f4e79", lw=2, label="Fitted curve (stretched exponential)")
    for p in picks:
        ax.annotate(f"#{p}: {V(p):.1f}", (p, V(p)), xytext=(6, 6), textcoords="offset points", fontsize=7)
    ax.set_xlabel("Overall pick"); ax.set_ylabel("Weighted career AV")
    ax.set_xlim(0, 260); ax.legend(frameon=False, fontsize=8)
    ax.set_title("Empirical pick-value curve", fontsize=10)
    fig.tight_layout(); fig.savefig(OUT / "pick_value_curve.png")


if __name__ == "__main__":
    main()

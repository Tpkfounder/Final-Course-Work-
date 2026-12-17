"""Transparent linear-weights value framework for 2023 MLB position players.
Run:  python fetch_data.py   (once, builds data/raw/batting_lines.csv)
      python framework.py    (writes outputs/*.csv)"""
import pandas as pd, numpy as np, os

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

TARGETS = ["Jose Ramirez", "Kyle Schwarber", "Luis Arraez"]

# ---------- Weight set A (primary): Tango, Lichtman and Dolphin, 'The Book' (2007) linear weights.
# Values are runs per event vs. an average PA; generic out = -0.26.
W_A = dict(single=.47, double=.77, triple=1.04, hr=1.40, ubb=.31, hbp=.34, ibb=.18,
           sb=.20, cs=-.38, out=-.26)
# ---------- Weight set B (sensitivity): FanGraphs Guts! 2023: wOBA weights / wOBA scale (1.204)
# -> runs above an out; IBB excluded (weight 0); runSB .200, runCS -.422. Source: fangraphs.com/guts.aspx
S = 1.204
W_B = dict(single=.883/S, double=1.244/S, triple=1.569/S, hr=2.004/S, ubb=.696/S, hbp=.726/S,
           ibb=0.0, sb=.200, cs=-.422, out=0.0)

# ---------- Baselines
# (1) 'Average qualifier' = mean value per PA of the 209 non-target qualifiers in the file.
# (2) 'Replacement'      = league-average hitter minus REPL_GAP runs/600 PA (Tango convention ~20),
#     where the average qualifier sits QUAL_OVER_LG runs/600 PA above the league-average hitter:
#     pool wOBA .333 vs FanGraphs 2023 MLB wOBA .318 -> (.333-.318)/1.204*600 = 7.5.
REPL_GAP = 20.0
QUAL_OVER_LG = 7.5

def events(d):
    e = pd.DataFrame(index=d.index)
    e["single"], e["double"], e["triple"], e["hr"] = d.singles, d.doubles, d.triples, d.home_runs
    e["ubb"] = d.walks - d.intentional_walks            # walks column includes IBB
    e["ibb"], e["hbp"] = d.intentional_walks, d.hit_by_pitch
    e["sb"], e["cs"] = d.stolen_bases, d.caught_stealing
    e["out"] = d.AB - d.H + d.sac_fly + d.sac_hit       # K, GIDP, SF, SH rolled into 'out'
    return e

def raw_value(d, W):
    e = events(d)
    return sum(e[k]*W[k] for k in W)

def load():
    df = pd.read_csv(os.path.join(HERE, "data", "raw", "batting_lines.csv"))
    assert (df.PA == df.AB+df.walks+df.hit_by_pitch+df.sac_fly+df.sac_hit).all()
    assert (df.H == df.singles+df.doubles+df.triples+df.home_runs).all()
    df["is_target"] = df.player_name.isin(TARGETS)
    return df

def woba(d):
    ubb = d.walks-d.intentional_walks
    num = .696*ubb+.726*d.hit_by_pitch+.883*d.singles+1.244*d.doubles+1.569*d.triples+2.004*d.home_runs
    return num.sum()/(d.AB+d.walks-d.intentional_walks+d.sac_fly+d.hit_by_pitch).sum()

def score(df, W, repl_gap=REPL_GAP, qual_over_lg=QUAL_OVER_LG):
    base = df[~df.is_target]
    lg = raw_value(base, W).sum()/base.PA.sum()          # average-qualifier value per PA
    o = df[["player_name","PA","is_target"]].copy()
    o["RAA"] = raw_value(df, W) - lg*df.PA               # runs above average qualifier
    o["RAA_600"] = o.RAA/df.PA*600
    o["RAR"] = o.RAA + (repl_gap+qual_over_lg)/600*df.PA # runs above replacement
    o["RAR_600"] = o.RAR/df.PA*600
    return o

def components(d, W, base):
    """Exact decomposition of RAA by event type vs the average qualifier (sums to RAA)."""
    e, eb = events(d), events(base)
    rate = eb.sum()/base.PA.sum()
    PA_EV = ["single","double","triple","hr","ubb","ibb","hbp","out"]
    Wo = {k:(W[k]-W["out"] if k in PA_EV else W[k]) for k in W}   # PA events measured vs an out (so no 'outs' line); SB/CS unchanged
    c = pd.DataFrame({k:(e[k]-rate[k]*d.PA)*Wo[k] for k in W})
    out = pd.DataFrame({"singles":c.single, "doubles+triples":c.double+c.triple, "HR":c.hr,
                        "walks+HBP":c.ubb+c.ibb+c.hbp, "SB/CS":c.sb+c.cs})
    out["RAA"] = out.sum(axis=1)
    assert np.allclose(out.RAA, raw_value(d,W) - raw_value(base,W).sum()/base.PA.sum()*d.PA)   # decomposition is exact
    return out

def se_per600(d, W):
    """Sampling noise (1 SE, runs per 600 PA) from the player's own multinomial event rates."""
    e = events(d); ks = ["single","double","triple","hr","ubb","ibb","hbp","out"]
    e["other"] = d.PA - e[ks].sum(axis=1)
    w = {k:W[k] for k in ks}; w["other"] = 0
    p = {k:e[k]/d.PA for k in w}
    m = sum(p[k]*w[k] for k in w); v = sum(p[k]*w[k]**2 for k in w) - m**2
    return np.sqrt(v*600)

# Tiers = percentile bands of runs-above-replacement among the 209 comparison qualifiers (targets excluded):
#   Tier 1 top 5% | Tier 2 75th-95th pct | Tier 3 25th-75th pct | Tier 4 bottom quartile
TIER_NAMES = ["Tier 1 - Elite (top 5%)","Tier 2 - Top-quartile regular","Tier 3 - Average regular","Tier 4 - Below-average regular"]
def tier_cuts(scored):
    p = scored.RAR[~scored.is_target]
    return p.quantile(.95), p.quantile(.75), p.quantile(.25)
def tier(rar, cuts):
    for c,name in zip(cuts, TIER_NAMES):
        if rar >= c: return name
    return TIER_NAMES[3]

if __name__ == "__main__":
    pd.set_option("display.width",220); pd.set_option("display.max_columns",30)
    os.makedirs("outputs", exist_ok=True)
    df = load(); base = df[~df.is_target]; t = df.is_target
    print("pool wOBA %.3f (n=%d, %d PA)" % (woba(base), len(base), base.PA.sum()))
    A, B = score(df, W_A), score(df, W_B); cutsA, cutsB = tier_cuts(A), tier_cuts(B)
    print('Tier cut RAR (95th,75th,25th) A:', [round(x,1) for x in cutsA], ' B:', [round(x,1) for x in cutsB])
    rows = []
    for nm in TARGETS:
        i = df.index[df.player_name==nm][0]
        rows.append(dict(player=nm, PA=df.PA[i], RAA=A.RAA[i], RAA_600=A.RAA_600[i], RAR=A.RAR[i], RAR_600=A.RAR_600[i],
                         SE_600=se_per600(df.loc[[i]],W_A).iloc[0], tier=tier(A.RAR[i],cutsA),
                         RAR_B=B.RAR[i], tier_B=tier(B.RAR[i],cutsB)))
    main = pd.DataFrame(rows).set_index("player"); print(main.round(1)); main.round(2).to_csv("outputs/player_values.csv")
    print("\nPool RAR percentiles (A):", A.RAR[~t].quantile([.1,.25,.5,.75,.9,.95]).round(1).to_dict())
    print("Pool RAA/600 percentiles (A):", A.RAA_600[~t].quantile([.1,.25,.5,.75,.9,.95]).round(1).to_dict())
    print("\nComponents of RAA (A weights):")
    comp = pd.concat({nm: components(df[df.player_name==nm], W_A, base).iloc[0] for nm in TARGETS}, axis=1).T
    print(comp.round(1)); comp.round(2).to_csv("outputs/components.csv")
    # ---- chart (optional: only if matplotlib is installed)
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        cats = ["singles","doubles+triples","HR","walks+HBP","SB/CS"]; labels = ["Singles","2B + 3B","HR","Walks + HBP","SB / CS"]
        cols = {"Luis Arraez":"#1f77b4","Kyle Schwarber":"#d95f02","Jose Ramirez":"#555555"}
        fig, ax = plt.subplots(figsize=(7.2,3.6)); w = 0.26
        for k,nm in enumerate(["Luis Arraez","Kyle Schwarber","Jose Ramirez"]):
            ax.bar([j+(k-1)*w for j in range(len(cats))], [comp.loc[nm,c] for c in cats], w, label=nm, color=cols[nm])
        ax.axhline(0,color="black",lw=0.8); ax.set_xticks(range(len(cats))); ax.set_xticklabels(labels)
        ax.set_ylabel("Runs vs. average qualifier (2023)"); ax.set_title("Where each player's value comes from", fontsize=11)
        ax.legend(frameon=False, fontsize=9); ax.spines[["top","right"]].set_visible(False)
        fig.tight_layout(); fig.savefig("outputs/components_chart.png", dpi=200); plt.close(fig)
    except ImportError:
        pass
    # ---- sensitivity grid
    grid=[]
    for wn,W in (("A: reference sheet",W_A),("B: FanGraphs 2023",W_B)):
        for gap in (15,20,25):
            S_ = score(df,W,repl_gap=gap); cu = tier_cuts(S_)
            for nm in TARGETS:
                i=df.index[df.player_name==nm][0]
                grid.append(dict(weights=wn,repl_gap=gap,player=nm,RAA_600=S_.RAA_600[i],RAR=S_.RAR[i],tier=tier(S_.RAR[i],cu)))
    g=pd.DataFrame(grid); g.round(1).to_csv("outputs/sensitivity.csv",index=False)
    print("\nSensitivity (RAR / tier):")
    print(g.pivot_table(index=["weights","repl_gap"],columns="player",values="RAR").round(1))
    print(g.pivot_table(index=["weights","repl_gap"],columns="player",values="tier",aggfunc="first"))
    # ---- IBB isolation: set A but IBB valued at 0
    W_A0 = dict(W_A, ibb=0.0); A0 = score(df,W_A0)
    print("\nSet A with IBB=0 (isolates IBB effect), RAR:", {nm: round(A0.RAR[df.index[df.player_name==nm][0]],1) for nm in TARGETS})
    # ---- RAA only on pool-percentile
    d = pd.concat({"A":A.set_index("player_name")[["PA","RAA","RAA_600","RAR","RAR_600"]]}).loc["A"]
    print("\nTarget IBB counts:", df[t].set_index("player_name")[["intentional_walks","walks","strikeouts","grounded_into_dp"]].to_dict("index"))
    rate_cuts = A.RAA_600[~t].quantile([.75,.9,.95]).round(1).to_dict()
    for nm in TARGETS:
        i=df.index[df.player_name==nm][0]
        print(nm,"RAR pctile in pool: %.0f%%  RAA/600 pctile: %.0f%%  SE(total RAR)=%.1f" % ((A.RAR[~t]<A.RAR[i]).mean()*100,(A.RAA_600[~t]<A.RAA_600[i]).mean()*100, se_per600(df.loc[[i]],W_A).iloc[0]*df.PA[i]/600))
    print("pool GIDP/PA %.4f ; expected GIDP for targets:" % (base.grounded_into_dp.sum()/base.PA.sum()), {nm: round(base.grounded_into_dp.sum()/base.PA.sum()*df.PA[df.player_name==nm].iloc[0],1) for nm in TARGETS})
    print("K excess vs pool:", {nm: round(df.strikeouts[df.player_name==nm].iloc[0]-base.strikeouts.sum()/base.PA.sum()*df.PA[df.player_name==nm].iloc[0],1) for nm in TARGETS})
    print("pool IBB/PA %.4f ; K%% pool %.3f" % (base.intentional_walks.sum()/base.PA.sum(), base.strikeouts.sum()/base.PA.sum()))
    df.assign(RAA_A=A.RAA,RAR_A=A.RAR,RAR600_A=A.RAR_600,tier_A=A.RAR.map(lambda r:tier(r,cutsA)),RAR_B=B.RAR,tier_B=B.RAR.map(lambda r:tier(r,cutsB))).round(2).to_csv("outputs/all_players_scored.csv",index=False)

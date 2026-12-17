"""Tracking data vendor evaluation: data QA, proof of concept, and cost model.

Run:  python analysis.py   (a few seconds; writes data/processed/ and outputs/)

POC question (written before opening the data):
    For each of our completed passes, how many opposing outfield players did the pass
    take out of play, and how much space did the ball arrive into?
Decision it informs: which passers (and which passing lanes) actually progress play,
for player evaluation and recruitment of midfielders. Event data only gives metres
forward; it cannot see where the defenders were.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Arc, Circle, FancyArrowPatch, Rectangle
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
PROC.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

OUR_TEAM, OPP_TEAM = "TEAM_A", "TEAM_B"   # Team A stands in for the buying club (illustration only)
HZ = 10
SPRINT_CAP = 12.0     # m/s; no footballer sustains more than ~11 m/s, so faster = artifact
SMOOTH_FRAMES = 5     # centred rolling mean, 0.5 s

log_lines = []
def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    log_lines.append(s)


# ------------------------------------------------------------------ load + schema
def load():
    # Files are .xlsx with comment lines above the header (6 in tracking, 4 in events)
    t = pd.read_excel(RAW / "tracking_sample.xlsx", skiprows=6)
    e = pd.read_excel(RAW / "event_sample.xlsx", skiprows=4)
    for c in ["frame_start", "frame_end"]:
        e[c] = e[c].astype(int)
    return t, e


def schema_checks(t, e):
    checks = {}
    checks["tracking_rows"] = len(t)
    checks["tracking_cols"] = t.shape[1]
    checks["event_rows"] = len(e)
    checks["frames"] = int(t.frame_id.nunique())
    checks["players_every_frame"] = bool((t.groupby("frame_id").size() == 22).all())
    checks["timestamp_equals_frame_over_10"] = bool(np.allclose(t.timestamp_sec, t.frame_id / HZ))
    checks["positions_missing"] = int(t[["x", "y", "ball_x", "ball_y"]].isna().sum().sum())
    checks["within_pitch"] = bool((t.x.abs() <= 52.6).all() and (t.y.abs() <= 34).all())
    checks["event_id_missing_rows"] = int(t.event_id.isna().sum())
    # ball position at an event's first/last frame equals the event's start/end coordinates
    fr = t.drop_duplicates("frame_id").set_index("frame_id")
    s_ok = np.allclose(fr.loc[e.frame_start, ["ball_x", "ball_y"]].values, e[["start_x", "start_y"]].values)
    e_ok = np.allclose(fr.loc[e.frame_end, ["ball_x", "ball_y"]].values, e[["end_x", "end_y"]].values)
    checks["ball_matches_event_start_end"] = bool(s_ok and e_ok)
    assert checks["players_every_frame"] and checks["timestamp_equals_frame_over_10"]
    assert checks["positions_missing"] == 0 and checks["ball_matches_event_start_end"]
    return checks


# ------------------------------------------------------------------ data-quality findings
def qa_findings(t, e):
    q = {}
    # 1. Direction of play. Dictionary: Team A attacks +x, Team B attacks -x.
    gk = t[t.player_role == "GK"].groupby("team_id").x.mean()
    q["gk_mean_x"] = {k: round(float(v), 1) for k, v in gk.items()}
    shots = e[e.event_type == "shot"][["event_id", "possession_id", "team_id", "end_x", "outcome"]]
    shots = shots.assign(expected_goal_x=np.where(shots.team_id == "TEAM_A", 52.5, -52.5))
    shots["direction_ok"] = np.sign(shots.end_x) == np.sign(shots.expected_goal_x)
    q["shots"] = shots.to_dict("records")
    gk_kick = e[(e.event_id == "E0007")].iloc[0]
    q["team_b_goal_kick_x"] = float(gk_kick.start_x)

    # 2. Event-window "snapping": the actor jumps to the ball, then jumps back.
    t = t.sort_values(["player_id", "frame_id"]).copy()
    dx = t.groupby("player_id").x.diff()
    dy = t.groupby("player_id").y.diff()
    t["speed_raw"] = np.hypot(dx, dy) * HZ
    t["x_s"] = t.groupby("player_id").x.transform(lambda s: s.rolling(SMOOTH_FRAMES, center=True, min_periods=1).mean())
    t["y_s"] = t.groupby("player_id").y.transform(lambda s: s.rolling(SMOOTH_FRAMES, center=True, min_periods=1).mean())
    t["speed_smooth"] = np.hypot(t.groupby("player_id").x_s.diff(), t.groupby("player_id").y_s.diff()) * HZ
    jumps = t[t.speed_raw > 30]   # > 3 m in one 0.1 s frame: a teleport, not noise
    q["teleports_over_3m_per_frame"] = int(len(jumps))
    q["teleport_max_m"] = round(float(jumps.speed_raw.max() / HZ), 1)
    q["teleports_by_team"] = jumps.team_id.value_counts().to_dict()
    # 3. Per-frame jitter inflates speed
    clean = t[t.speed_raw <= 30]
    q["median_speed_raw"] = round(float(clean.speed_raw.median()), 1)
    q["median_speed_smooth"] = round(float(t[t.speed_raw <= 30].speed_smooth.median()), 1)
    q["share_frames_over_sprint_cap_raw"] = round(float((clean.speed_raw > SPRINT_CAP).mean()), 3)
    jumps[["frame_id", "possession_id", "player_id", "player_role", "x", "y", "speed_raw", "event_id"]] \
        .sort_values("speed_raw", ascending=False).to_csv(PROC / "qa_teleports.csv", index=False)
    return q


# ------------------------------------------------------------------ POC
def goal_side(opp_xy, ball_x, attack_dir, buffer_m=0.0):
    """Opposing outfield players more than buffer_m past the ball, toward the goal we attack."""
    return int(((opp_xy.x - ball_x) * attack_dir > buffer_m).sum())


def poc(t, e, window=0, buffer_m=0.0):
    """Defenders bypassed and space at arrival, for our completed passes.

    window: average opponent positions over +/- window frames (noise check).
    buffer_m: a defender counts as goal-side only if more than buffer_m metres past the ball.
    """
    passes = e[(e.team_id == OUR_TEAM) & (e.event_type == "pass") & (e.outcome == "success")]
    opp = t[(t.team_id == OPP_TEAM) & (t.player_role != "GK")]
    opp_all = t[t.team_id == OPP_TEAM]
    ball = t.drop_duplicates("frame_id").set_index("frame_id")[["ball_x", "ball_y"]]
    attack_dir = 1   # Team A attacks +x (verified: GK at -45, shots end at +52.5)

    def opp_at(df, f):
        w = df[(df.frame_id >= f - window) & (df.frame_id <= f + window)]
        return w.groupby("player_id")[["x", "y"]].mean()

    rows = []
    for _, r in passes.iterrows():
        fs, fe = r.frame_start, r.frame_end
        bs, be = ball.loc[fs], ball.loc[fe]
        before = goal_side(opp_at(opp, fs), bs.ball_x, attack_dir, buffer_m)
        after = goal_side(opp_at(opp, fe), be.ball_x, attack_dir, buffer_m)
        o_end = opp_at(opp_all, fe)
        o_start = opp_at(opp_all, fs)
        rows.append({
            "event_id": r.event_id, "possession_id": r.possession_id,
            "passer": r.player_id, "receiver": r.receiver_player_id,
            "start_x": r.start_x, "start_y": r.start_y, "end_x": r.end_x, "end_y": r.end_y,
            "metres_forward": r.end_x - r.start_x,
            "pass_length_m": round(float(np.hypot(r.end_x - r.start_x, r.end_y - r.start_y)), 1),
            "goal_side_before": before, "goal_side_after": after,
            "defenders_bypassed": before - after,
            "space_at_arrival_m": round(float(np.hypot(o_end.x - be.ball_x, o_end.y - be.ball_y).min()), 1),
            "pressure_on_passer_m": round(float(np.hypot(o_start.x - bs.ball_x, o_start.y - bs.ball_y).min()), 1),
        })
    return pd.DataFrame(rows)


def spearman(a, b):
    return float(pd.Series(a).rank().corr(pd.Series(b).rank()))


# ------------------------------------------------------------------ scale + cost
def size_and_scale(t):
    csv_bytes = len(t.to_csv(index=False).encode())
    pq = PROC / "_size_probe.parquet"
    t.to_parquet(pq, index=False, compression="zstd")
    pq_bytes = pq.stat().st_size
    pq.unlink()
    rows = len(t)
    s = {
        "sample_seconds": t.frame_id.nunique() / HZ,
        "sample_rows": rows,
        "csv_bytes_per_row": round(csv_bytes / rows, 1),
        "parquet_bytes_per_row_sample": round(pq_bytes / rows, 1),
    }
    # Scale-up assumptions (README explains each)
    A = dict(match_minutes=96, entities=23, matches_per_season=380, seasons=4,   # current + 3 archive
             parquet_bytes_per_row=20, raw_xml_multiple=8)
    rows_per_match = A["match_minutes"] * 60 * HZ * A["entities"]
    matches = A["matches_per_season"] * A["seasons"]
    total_rows = rows_per_match * matches
    s.update(A)
    s["rows_per_match"] = rows_per_match
    s["rows_per_season"] = rows_per_match * A["matches_per_season"]
    s["total_rows_4_seasons"] = total_rows
    s["parquet_gb_4_seasons"] = total_rows * A["parquet_bytes_per_row"] / 1e9
    s["csv_gb_4_seasons"] = round(total_rows * s["csv_bytes_per_row"] / 1e9, 1)
    s["raw_xml_gb_4_seasons"] = round(s["csv_gb_4_seasons"] * A["raw_xml_multiple"], 0)
    return s


COST_INPUTS = {
    # name: (low, high, unit / note)
    "subscription": (240_000, 240_000, "$ per year, vendor quote"),
    "setup_hours": (40, 160, "one-time; vendor scenario says 40-80, high end doubles it for QA checks"),
    "eng_rate": (75, 125, "$ per hour, loaded (internal or contractor)"),
    "maint_hours_per_week": (4, 6, "vendor scenario"),
    "maint_weeks_year1": (40, 40, "weeks running after Q1 setup"),
    "maint_weeks_steady": (52, 52, "weeks"),
    "analyst_fte": (0.5, 1.0, "share of one analyst on tracking work (1.0 = new hire)"),
    "analyst_cost": (85_000, 110_000, "$ per FTE-year, loaded"),
    "head_fte": (0.05, 0.10, "head of analytics oversight"),
    "head_cost": (140_000, 140_000, "$ per FTE-year, loaded"),
    "storage_gb": (100, 1_500, "parquet only (low) to raw XML kept (high)"),
    "storage_rate": (0.023, 0.023, "$ per GB-month, standard cloud object storage"),
    "compute_tooling": (4_000, 25_000, "$ per year: warehouse/query compute, notebooks, BI seats"),
    "event_feed_offset": (-80_000, -80_000, "$ per year if MeridianTrack events replace the current feed"),
}


def cost_model():
    I = {k: {"low": v[0], "high": v[1], "note": v[2]} for k, v in COST_INPUTS.items()}
    out = {}
    for sc in ["low", "high"]:
        g = {k: I[k][sc] for k in I}
        lines_y1 = {
            "Subscription": g["subscription"],
            "Setup engineering (ingestion, storage, query patterns)": g["setup_hours"] * g["eng_rate"],
            "Pipeline maintenance": g["maint_hours_per_week"] * g["maint_weeks_year1"] * g["eng_rate"],
            "Analyst time to use the data": g["analyst_fte"] * g["analyst_cost"],
            "Head of analytics oversight": g["head_fte"] * g["head_cost"],
            "Storage": g["storage_gb"] * g["storage_rate"] * 12,
            "Compute and tooling": g["compute_tooling"],
        }
        lines_ss = dict(lines_y1)
        lines_ss["Setup engineering (ingestion, storage, query patterns)"] = 0
        lines_ss["Pipeline maintenance"] = g["maint_hours_per_week"] * g["maint_weeks_steady"] * g["eng_rate"]
        out[sc] = {
            "year1_lines": lines_y1, "steady_lines": lines_ss,
            "year1_total": sum(lines_y1.values()), "steady_total": sum(lines_ss.values()),
            "internal_year1": sum(lines_y1.values()) - g["subscription"],
            "internal_steady": sum(lines_ss.values()) - g["subscription"],
        }
    # Net of dropping the $80k event-only feed (applied to both ends of the range)
    for sc in ["low", "high"]:
        out[sc]["year1_net_of_event_swap"] = out[sc]["year1_total"] - 80_000
        out[sc]["steady_net_of_event_swap"] = out[sc]["steady_total"] - 80_000
    return I, out


# ------------------------------------------------------------------ figure
def draw_pitch(ax):
    lw, c = 1.0, "#9a9a9a"
    ax.add_patch(Rectangle((-52.5, -34), 105, 68, fill=False, lw=lw, ec=c))
    ax.plot([0, 0], [-34, 34], c=c, lw=lw)
    ax.add_patch(Circle((0, 0), 9.15, fill=False, lw=lw, ec=c))
    for s in (-1, 1):
        ax.add_patch(Rectangle((s * 52.5 - (16.5 if s > 0 else 0), -20.16), 16.5, 40.32, fill=False, lw=lw, ec=c))
        ax.add_patch(Rectangle((s * 52.5 - (5.5 if s > 0 else 0), -9.16), 5.5, 18.32, fill=False, lw=lw, ec=c))
        ax.plot([s * 52.5, s * 52.5], [-3.66, 3.66], c="#555555", lw=3)
    ax.set_xlim(-54, 54)
    ax.set_ylim(-35.5, 35.5)
    ax.set_aspect("equal")
    ax.axis("off")


def figure(t, p):
    # ordinal blue ramp (validated reference palette steps 250 / 500 / 700)
    shade = {0: "#84b9f3", 3: "#2370cd", 4: "#0e3d7e"}
    fig, ax = plt.subplots(figsize=(7.2, 4.0), dpi=200)
    draw_pitch(ax)
    # Opponent outfield at the moment E0005 arrives: shows why it bypassed everyone
    key = p.sort_values(["defenders_bypassed", "metres_forward"], ascending=[False, True]).iloc[0]
    opp = t[(t.frame_id == int(key_frame_end(key, t))) & (t.team_id == OPP_TEAM) & (t.player_role != "GK")]
    ax.scatter(opp.x, opp.y, s=30, facecolors="white", edgecolors="#c0392b", linewidths=1.3, zorder=3)
    ax.scatter([-50], [-30.5], s=30, facecolors="white", edgecolors="#c0392b", linewidths=1.3)
    ax.text(-48.3, -30.5, f"Opponent outfield players at the moment {key.event_id} arrives (ball is behind all ten)",
            fontsize=6.3, color="#222222", va="center")
    label_xy = {"E0001": (-25, -7), "E0003": (12, -22.5), "E0005": (44, -22), "E0014": (-31, 9),
                "E0016": (-4, 21), "E0018": (42, 21)}
    for _, r in p.iterrows():
        col = shade.get(int(r.defenders_bypassed), "#2370cd")
        ax.add_patch(FancyArrowPatch((r.start_x, r.start_y), (r.end_x, r.end_y), arrowstyle="-|>",
                                     mutation_scale=10, lw=2.2, color=col, zorder=4, shrinkA=0, shrinkB=0))
        lx, ly = label_xy.get(r.event_id, ((r.start_x + r.end_x) / 2, (r.start_y + r.end_y) / 2 + 3))
        ax.text(lx, ly, f"{r.event_id}\n{r.metres_forward:.0f} m fwd | {int(r.defenders_bypassed)} bypassed",
                fontsize=6.3, ha="center", va="center", color="#222222", linespacing=1.15,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#dddddd", lw=0.5), zorder=5)
    ax.annotate("Attacking direction", xy=(50, -30.5), xytext=(33, -30.5), fontsize=6.3, color="#555555",
                va="center", arrowprops=dict(arrowstyle="->", color="#555555", lw=0.8))
    ax.set_title("Our six completed passes: metres forward (event data can see) vs. defenders bypassed (needs tracking)",
                 fontsize=7.8, loc="left", color="#222222")
    fig.tight_layout(pad=0.2)
    fig.savefig(OUT / "poc_passes_defenders_bypassed.png", bbox_inches="tight")
    plt.close(fig)
    return key.event_id


def key_frame_end(key, t):
    return key["_frame_end"]


# ------------------------------------------------------------------ main
def main():
    t, e = load()
    log("Loaded tracking", t.shape, "events", e.shape)
    checks = schema_checks(t, e)
    log("Schema checks:", json.dumps(checks))
    qa = qa_findings(t, e)
    log("QA findings:", json.dumps(qa, default=str))

    p = poc(t, e)
    p["_frame_end"] = e.set_index("event_id").loc[p.event_id, "frame_end"].values
    rho = spearman(p.metres_forward, p.defenders_bypassed)
    log("POC table\n" + p.drop(columns="_frame_end").to_string(index=False))
    log("Spearman rank corr, metres forward vs defenders bypassed:", round(rho, 2))

    # Robustness: noise smoothing and goal-side buffer
    rob = []
    for w in [0, 2, 5]:
        for b in [0.0, 1.0, 2.0]:
            pp = poc(t, e, window=w, buffer_m=b)
            rob.append({"window_frames": w, "buffer_m": b,
                        **{f"bypassed_{k}": int(v) for k, v in zip(pp.event_id, pp.defenders_bypassed)},
                        "E0005_goal_side_after": int(pp.set_index("event_id").loc["E0005", "goal_side_after"]),
                        "E0018_goal_side_before": int(pp.set_index("event_id").loc["E0018", "goal_side_before"])})
    rob = pd.DataFrame(rob)
    rob.to_csv(PROC / "poc_robustness.csv", index=False)
    log("Robustness (defenders bypassed by smoothing window / buffer)\n" + rob.to_string(index=False))
    # What holds in every setting: E0005 arrives behind the whole back line; E0018 bypasses nobody;
    # the two 27 m passes (E0014, E0016) always bypass 3.
    robust = {
        "E0005_arrives_behind_all_outfield_in_all_settings": bool((rob.E0005_goal_side_after == 0).all()),
        "E0005_bypassed_range": [int(rob.bypassed_E0005.min()), int(rob.bypassed_E0005.max())],
        "E0005_bypassed_at_least_2_when_buffer_le_1m": bool((rob[rob.buffer_m <= 1].bypassed_E0005 >= 2).all()),
        "E0018_bypassed_always_0": bool((rob.bypassed_E0018 == 0).all()),
        "E0014_E0016_always_3": bool(((rob.bypassed_E0014 == 3) & (rob.bypassed_E0016 == 3)).all()),
    }
    top_always = robust
    log("Robustness summary:", json.dumps(robust))

    key = figure(t, p)
    p.drop(columns="_frame_end").to_csv(PROC / "poc_pass_metrics.csv", index=False)

    s = size_and_scale(t)
    log("Size and scale:", json.dumps(s))
    I, c = cost_model()
    for sc in ["low", "high"]:
        log(f"Cost {sc}: year1 {c[sc]['year1_total']:,.0f}  steady {c[sc]['steady_total']:,.0f}  "
            f"internal y1 {c[sc]['internal_year1']:,.0f}")
    pd.DataFrame([{"input": k, "low": v["low"], "high": v["high"], "note": v["note"]} for k, v in I.items()]) \
        .to_csv(PROC / "cost_inputs.csv", index=False)

    summary = {"schema_checks": checks, "qa": qa, "poc": p.drop(columns="_frame_end").to_dict("records"),
               "spearman_fwd_vs_bypassed": round(rho, 3), "key_pass": key,
               "robustness": top_always,
               "scale": s, "cost_inputs": I, "cost": c}
    (PROC / "summary.json").write_text(json.dumps(summary, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    (OUT / "run_log.txt").write_text("\n".join(log_lines) + "\n")


if __name__ == "__main__":
    main()

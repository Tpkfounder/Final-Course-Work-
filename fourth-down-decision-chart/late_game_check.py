"""
Supports the late-game override advice on the chart.
Rebuilds the yard-by-yard grid for three 4th-quarter situations and reports how
many of the chart's states change call versus the normal-game grid.
Run after analysis.py:   python late_game_check.py
"""
import json
import sys
import os

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analysis as A  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def situation(n, sd, lo, hi, seed=A.SEED):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"sd": np.full(n, sd), "gsr": rng.uniform(lo, hi, n), "to_us": 3, "to_them": 3,
                         "home": rng.integers(0, 2, n), "rec2h": 0})


def main():
    d = A.prep(A.load())
    m, _ = A.fit_wp(d)
    inp = A.fit_inputs(d)
    ko = A.kickoff_spot(d)
    base = pd.read_csv(os.path.join(A.OUT, "grid_by_yard.csv"))
    out = {}
    cases = {"Q4 6-10 min, trailing by 4": (-4, 360, 600), "Q4 6-10 min, trailing by 7": (-7, 360, 600),
             "Q4 6-10 min, leading by 4": (4, 360, 600), "Q4 6-10 min, leading by 7": (7, 360, 600),
             "Q4 6-10 min, tied": (0, 360, 600)}
    rows = []
    for name, (sd, lo, hi) in cases.items():
        cy, ct, sv = A.grid_states(m, inp, ko, situation(100, sd, lo, hi))
        g = A.grid_table(inp, cy, ct, sv)
        mg = base.merge(g[["yardline_100", "ydstogo", "rec"]], on=["yardline_100", "ydstogo"], suffixes=("", "_late"))
        mg = mg[mg.ydstogo <= 10]
        w = mg.n_4th_downs + 1
        chg = mg.rec != mg.rec_late
        res = {"share_changed": float(np.average(chg, weights=w))}
        for a in ["GO", "FG", "PUNT"]:
            res[f"share_{a}_normal"] = float(np.average(mg.rec == a, weights=w))
            res[f"share_{a}_late"] = float(np.average(mg.rec_late == a, weights=w))
        # deepest own-territory yardline where 4th and 3 is still GO
        for t in (1, 3, 5):
            s = g[(g.ydstogo == t) & (g.rec == "GO")]
            res[f"go_4th_and_{t}_from_yl_up_to"] = int(s.yardline_100.max()) if len(s) else None
        out[name] = res
        g.assign(situation=name).to_csv(os.path.join(A.OUT, f"late_grid_{sd:+d}.csv"), index=False)
    with open(os.path.join(A.OUT, "late_game_check.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

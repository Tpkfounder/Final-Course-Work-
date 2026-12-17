"""
Builds analysis_workbook.xlsx from the processed outputs of analysis.py.
The expected values, recommendations and the legacy cost are live Excel formulas
on top of the model inputs, so the go-rate lever on the Summary sheet re-runs them.
Run after analysis.py:   python build_workbook.py
"""
import json
import os

import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "data", "processed")
S = json.load(open(os.path.join(P, "summary.json")))
FONT = "Arial"
BLUE = Font(name=FONT, color="0000FF")
BOLD = Font(name=FONT, bold=True)
HDR_FILL = PatternFill("solid", fgColor="D9D9D9")
YELLOW = PatternFill("solid", fgColor="FFFF00")


def style_all(ws):
    for row in ws.iter_rows():
        for c in row:
            if c.font is None or c.font.name != FONT:
                c.font = Font(name=FONT, bold=c.font.bold if c.font else False,
                              color=c.font.color if c.font else None)


def header(ws, row, names, widths=None):
    for j, n in enumerate(names, 1):
        c = ws.cell(row=row, column=j, value=n)
        c.font = BOLD; c.fill = HDR_FILL; c.alignment = Alignment(wrap_text=True, vertical="top")
        if widths:
            ws.column_dimensions[get_column_letter(j)].width = widths[j - 1] if j - 1 < len(widths) else 12


def write_df(ws, df, start_row, pct_cols=(), dec_cols=(), blue=True):
    header(ws, start_row, list(df.columns), [14] * len(df.columns))
    for i, r in enumerate(df.itertuples(index=False), start_row + 1):
        for j, v in enumerate(r, 1):
            if isinstance(v, float) and pd.isna(v):
                v = None
            c = ws.cell(row=i, column=j, value=v)
            if blue and not isinstance(v, str):
                c.font = BLUE
            name = df.columns[j - 1]
            if name in pct_cols:
                c.number_format = "0.0%"
            elif name in dec_cols:
                c.number_format = "0.000"


wb = Workbook()

# ---------------------------------------------------------------- Summary
ws = wb.active; ws.title = "Summary"
ws["A1"] = "Fourth-down decision chart. Analysis workbook"; ws["A1"].font = Font(name=FONT, bold=True, size=14)
ws["A2"] = "Blue = values from analysis.py (model inputs, data counts). Black = Excel formulas. Yellow = lever you can change."
ws["A4"] = "Go-rate adjustment (subtract from every conversion chance)"; ws["B4"] = 0.0
ws["B4"].fill = YELLOW; ws["B4"].font = BLUE; ws["B4"].number_format = "0.0%"
ws["B4"].comment = Comment("0 = base case. The low scenario uses 5% (true go rates five points lower "
                           "than observed, for teams choosing easy spots).", "TPK")
ws["A6"] = "Legacy chart cost, from the Cost sheet"; ws["A6"].font = BOLD
ws["A7"] = "Team-games in the data"; ws["B7"] = S["cost"]["team_games"]; ws["B7"].font = BLUE
ws["A8"] = "Fourth downs the chart governs (Q1-Q4, not last 2:00 of a half, score within 16)"
ws["B8"] = "=COUNT(Cost!G:G)"
ws["A9"] = "Of those, legacy and new chart disagree"; ws["B9"] = "=SUMPRODUCT((Cost!T2:T{n}<>Cost!U2:U{n})*1)".replace("{n}", str(1 + len(pd.read_csv(os.path.join(P, "legacy_cost_by_play.csv")))))
ws["A10"] = "WP gained, all plays (sum of deltas)"; ws["B10"] = "=SUM(Cost!AA:AA)"; ws["B10"].number_format = "0.00"
ws["A11"] = "Wins per 17-game season (= B10 / B7 x 17)"; ws["B11"] = "=B10/B7*17"; ws["B11"].number_format = "0.00"
ws["A12"] = "Disagreements per 17-game season"; ws["B12"] = "=B9/B7*17"; ws["B12"].number_format = "0.0"
ws["A13"] = "Check: analysis.py base value"; ws["B13"] = S["cost"]["base_wins_per_season"]; ws["B13"].font = BLUE
ws["B13"].number_format = "0.00"
ws["A14"] = "Difference (should be 0.00 when B4 = 0)"; ws["B14"] = "=IF(B4=0,B11-B13,\"lever moved\")"
ws["B14"].number_format = "0.0000"

ws["A16"] = "Reported range (wins per season), from analysis.py"; ws["A16"].font = BOLD
rows = [("Base case", S["cost"]["base_wins_per_season"]),
        ("Bootstrap 5th percentile (100 refits by game)", S["cost"]["boot_p05"]),
        ("Bootstrap 95th percentile", S["cost"]["boot_p95"]),
        ("Go rates 5 points lower (set B4 to 5% to reproduce)", S["cost"]["haircut_5pts"]),
        ("Count only cells that are not close calls", S["cost"]["clear_cells_only"]),
        ("Ceiling: perfect play-by-play calls vs legacy", S["cost"]["play_level_optimum_vs_legacy"]),
        ("For reference: league's actual calls vs new chart", S["cost"]["league_actual_vs_new_chart"])]
for i, (a, b) in enumerate(rows, 17):
    ws.cell(row=i, column=1, value=a); c = ws.cell(row=i, column=2, value=b); c.font = BLUE; c.number_format = "0.00"
ws["A25"] = "Where the cost comes from (per 17-game season)"; ws["A25"].font = BOLD
sw = pd.read_csv(os.path.join(P, "legacy_cost_by_switch.csv"))
write_df(ws, sw[["leg_new", "n", "n_per_team_season", "per_team_season"]].rename(columns={
    "leg_new": "Legacy -> new", "n": "Plays (4 seasons)", "n_per_team_season": "Plays per team-season",
    "per_team_season": "Wins per team-season"}), 26, dec_cols=("Plays per team-season", "Wins per team-season"))
ws.column_dimensions["A"].width = 62; ws.column_dimensions["B"].width = 16

# ---------------------------------------------------------------- Inputs
wi = wb.create_sheet("Inputs")
wi["A1"] = "Empirical inputs (all from the 2022-2025 play-by-play)"; wi["A1"].font = BOLD
wi["A2"] = ("Conversion: each distance's 4th-down rate shrunk toward the 3rd-down rate at the same distance "
            f"with the weight of {S['prior_k']} attempts, then forced to fall with distance. Goal-to-go is separate.")
conv = pd.read_csv(os.path.join(P, "conversion_rates.csv"))
write_df(wi, conv.rename(columns={"p_conv_model": "p_conv_used", "p_conv_model_goal_to_go": "p_conv_used_goal_to_go"}),
         4, pct_cols=("rate_4th_raw", "rate_3rd_raw", "p_conv_used", "p_conv_used_goal_to_go"))
r0 = 4 + len(conv) + 3
wi.cell(row=r0 - 1, column=1, value="Field goals: logistic regression of make on kick distance (yard line + 18). "
        f"Intercept {S['fg_coef'][0]:.4f}, slope {S['fg_coef'][1]:.4f}. No FG option past a 63-yard kick.")
fg = pd.read_csv(os.path.join(P, "fg_make_rates.csv"))
write_df(wi, fg.rename(columns={"band": "kick_dist_band"}), r0, pct_cols=("make_rate_raw", "make_model_mid"))
r1 = r0 + len(fg) + 3
wi.cell(row=r1 - 1, column=1, value="Punts: opponent's next snap (yardline_100) by punt spot. Band means joined by straight lines.")
pt = pd.read_csv(os.path.join(P, "punt_outcomes.csv"))
write_df(wi, pt.rename(columns={"band": "punt_spot_band"}), r1, dec_cols=("opp_start_mean", "opp_start_model_mid", "net_yards_model_mid"))
r2 = r1 + len(pt) + 2
for k, (a, b) in enumerate([("Mean extra yards beyond the sticks on a conversion", S["conv_extra_yards"]),
                            ("Opponent start after a score (2024-25 kickoff rules), yardline_100", S["kickoff_spot"]),
                            ("Points for a TD (TD + expected extra point)", 6.95),
                            ("WP surrogate holdout RMSE vs nflverse wp", S["wp_model"]["rmse"])]):
    wi.cell(row=r2 + k, column=1, value=a); c = wi.cell(row=r2 + k, column=2, value=b); c.font = BLUE; c.number_format = "0.000"
wi.column_dimensions["A"].width = 16

# ---------------------------------------------------------------- EV grid (formulas)
wg = wb.create_sheet("EV_Grid")
g = pd.read_csv(os.path.join(P, "grid_by_yard.csv"))
cols = ["yardline_100", "ydstogo", "p_conv", "p_fg", "wp_go_success", "wp_go_fail", "wp_fg_make", "wp_fg_miss", "wp_punt"]
names = cols + ["EV go", "EV FG", "EV punt", "Best", "Edge (WP)", "Legacy", "Differs", "n 4th downs (cell)",
                "n go attempts (cell)", "Bootstrap agree", "Fragile", "Best under EP objective"]
wg["A1"] = ("Every 4th-down state, neutral game (Q1-Q3, score within 8; 400 real game contexts averaged). "
            "Blue = model state values from analysis.py. EV columns are formulas: "
            "EV go = p_conv x WP(success) + (1 - p_conv) x WP(fail), etc. Go-rate lever is Summary!B4.")
header(wg, 2, names, [10, 9, 9, 9, 11, 11, 11, 11, 10, 10, 10, 10, 9, 10, 9, 9, 11, 11, 11, 9, 12])
for i, r in enumerate(g.itertuples(index=False), 3):
    vals = [r.yardline_100, r.ydstogo, r.p_conv, (r.p_fg if r.yardline_100 <= 45 else None), r.wp_go_success,
            r.wp_go_fail, r.wp_fg_make, r.wp_fg_miss, r.wp_punt]
    for j, v in enumerate(vals, 1):
        c = wg.cell(row=i, column=j, value=v); c.font = BLUE
        if j >= 3:
            c.number_format = "0.000"
    wg.cell(row=i, column=10, value=f"=MAX(0,C{i}-Summary!$B$4)*E{i}+(1-MAX(0,C{i}-Summary!$B$4))*F{i}")
    wg.cell(row=i, column=11, value=f'=IF(D{i}="","",D{i}*G{i}+(1-D{i})*H{i})')
    wg.cell(row=i, column=12, value=f"=I{i}")
    wg.cell(row=i, column=13, value=f'=IF(AND(J{i}>=L{i},OR(K{i}="",J{i}>=K{i})),"GO",IF(AND(K{i}<>"",K{i}>=L{i}),"FG","PUNT"))')
    wg.cell(row=i, column=14, value=f'=MAX(J{i},K{i},L{i})-LARGE(J{i}:L{i},2)')
    for j in (10, 11, 12, 14):
        wg.cell(row=i, column=j).number_format = "0.000"
    wg.cell(row=i, column=15, value=r.legacy)
    wg.cell(row=i, column=16, value=f'=IF(M{i}<>O{i},"yes","")')
    for j, v in zip((17, 18, 19, 20, 21), (r.n_4th_downs, r.n_go_attempts, r.boot_agree, bool(r.fragile), r.rec_ep)):
        c = wg.cell(row=i, column=j, value=v); c.font = BLUE
    wg.cell(row=i, column=19).number_format = "0%"
last_g = 2 + len(g)
wg.freeze_panes = "C3"
for txt, col in (("GO", "2A78D6"), ("FG", "EB6834"), ("PUNT", "C9C8C3")):
    wg.conditional_formatting.add(f"M3:M{last_g}", CellIsRule(operator="equal", formula=[f'"{txt}"'],
                                  fill=PatternFill("solid", fgColor=col)))

# ---------------------------------------------------------------- Chart sheet
wc = wb.create_sheet("Chart")
ch = pd.read_csv(os.path.join(P, "chart_buckets.csv"))
COLS = ["1", "2", "3", "4", "5", "6-7", "8-10", "11+"]
ROWS = list(ch.row.drop_duplicates())[::-1]   # opponent goal on top
wc["A1"] = ("New chart (one call per cell = the call that wins at most yard-by-yard states in the cell, weighted by how "
            "often teams face them). Lower case = close call. Legacy chart to the right. Image of the sideline version below.")
key = {(r.row, r.col): r for r in ch.itertuples()}
for side, off, title in (("new", 0, "NEW CHART"), ("legacy", 11, "LEGACY CHART")):
    wc.cell(row=3, column=1 + off, value=title).font = BOLD
    wc.cell(row=4, column=1 + off, value="Ball on / yards to go").font = BOLD
    for j, cl in enumerate(COLS):
        c = wc.cell(row=4, column=2 + off + j, value=cl); c.font = BOLD; c.alignment = Alignment(horizontal="center")
    for i, rl in enumerate(ROWS):
        wc.cell(row=5 + i, column=1 + off, value=rl).font = BOLD
        for j, cl in enumerate(COLS):
            r = key.get((rl, cl))
            if r is None or not r.valid:
                continue
            v = (r.rec.lower() if r.close else r.rec) if side == "new" else r.legacy
            c = wc.cell(row=5 + i, column=2 + off + j, value=v); c.alignment = Alignment(horizontal="center")
            col = {"GO": "2A78D6", "FG": "EB6834", "PUNT": "C9C8C3"}[v.upper()]
            if side == "new" and r.close:
                col = {"GO": "B7D3F6", "FG": "F8C9B4", "PUNT": "ECEBE7"}[v.upper()]
            c.fill = PatternFill("solid", fgColor=col)
for col in range(1, 21):
    wc.column_dimensions[get_column_letter(col)].width = 9
wc.column_dimensions["A"].width = 12; wc.column_dimensions["L"].width = 12
img = Image(os.path.join(HERE, "outputs", "fourth_down_chart.png")); img.width, img.height = 638, 825
wc.add_image(img, "A27")

# ---------------------------------------------------------------- Sample sizes by chart cell
wn = wb.create_sheet("Sample_Sizes")
wn["A1"] = ("Per chart cell: real 4th downs and go attempts (2022-2025, Q1-Q4). Conversion chances are estimated by distance "
            "across the whole field, so the driving sample for a GO threshold is the distance total on the Inputs sheet, "
            "not the cell count. Cells with fewer than 10 go attempts rest on that pooling.")
out = ch[ch.valid][["row", "col", "rec", "close", "gap_wp", "boot_agree", "rec_haircut", "rec_ep", "legacy",
                    "n_4th_downs", "n_go_attempts"]].copy()
out["thin_go_sample"] = out.n_go_attempts < 10
write_df(wn, out, 3, pct_cols=("boot_agree",), dec_cols=("gap_wp",))

# ---------------------------------------------------------------- Cost (formulas)
wk = wb.create_sheet("Cost")
cp = pd.read_csv(os.path.join(P, "legacy_cost_by_play.csv"))
names = ["season", "game_id", "play_id", "posteam", "qtr", "secs_left", "yardline_100", "ydstogo", "score_diff",
         "p_conv", "p_fg", "wp_go_success", "wp_go_fail", "wp_fg_make", "wp_fg_miss", "wp_punt",
         "EV go", "EV FG", "EV punt", "Legacy call", "New chart call", "Actual call",
         "WP legacy call", "WP new call", "check: python delta", "note", "Delta WP (new - legacy)"]
header(wk, 1, names, [7, 16, 8, 7, 5, 8, 8, 7, 7] + [9] * 18)
for i, r in enumerate(cp.itertuples(index=False), 2):
    vals = [r.season, r.game_id, r.play_id, r.posteam, r.qtr, r.game_seconds_remaining, r.yardline_100, r.ydstogo,
            r.score_differential, r.p_conv, (r.p_fg if r.yardline_100 <= 45 else None), r.wp_go_success, r.wp_go_fail,
            r.wp_fg_make, r.wp_fg_miss, r.wp_punt]
    for j, v in enumerate(vals, 1):
        c = wk.cell(row=i, column=j, value=v); c.font = BLUE
        if j >= 10:
            c.number_format = "0.000"
    wk.cell(row=i, column=17, value=f"=MAX(0,J{i}-Summary!$B$4)*L{i}+(1-MAX(0,J{i}-Summary!$B$4))*M{i}")
    wk.cell(row=i, column=18, value=f'=IF(K{i}="","",K{i}*N{i}+(1-K{i})*O{i})')
    wk.cell(row=i, column=19, value=f"=P{i}")
    for j, v in ((20, r.legacy), (21, r.new_chart), (22, r.actual)):
        c = wk.cell(row=i, column=j, value=v); c.font = BLUE
    wk.cell(row=i, column=23, value=f'=IF(T{i}="GO",Q{i},IF(T{i}="FG",R{i},S{i}))')
    wk.cell(row=i, column=24, value=f'=IF(U{i}="GO",Q{i},IF(U{i}="FG",R{i},S{i}))')
    c = wk.cell(row=i, column=25, value=r.delta_wp); c.font = BLUE
    wk.cell(row=i, column=27, value=f"=X{i}-W{i}")
    for j in (17, 18, 19, 23, 24, 25, 27):
        wk.cell(row=i, column=j).number_format = "0.0000"
wk.freeze_panes = "G2"

for w in wb.worksheets:
    style_all(w)
wb.save(os.path.join(HERE, "analysis_workbook.xlsx"))
print("workbook written")

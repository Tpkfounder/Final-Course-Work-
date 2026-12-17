"""Build analysis_workbook.xlsx from data/processed/. Cost model and scale-up are live formulas."""
import json
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT = Path(__file__).resolve().parent
PROC = ROOT / "data" / "processed"
S = json.loads((PROC / "summary.json").read_text())

BLUE = Font(color="0000FF")
BOLD = Font(bold=True)
H = Font(bold=True, size=12)
YEL = PatternFill("solid", fgColor="FFF2CC")
HDR = PatternFill("solid", fgColor="D9D9D9")
thin = Side(style="thin", color="BFBFBF")
BOX = Border(top=thin, bottom=thin, left=thin, right=thin)
USD = '$#,##0;($#,##0);"-"'

wb = Workbook()

# ------------------------------------------------------------------ Inputs
wi = wb.active
wi.title = "Cost_Inputs"
wi["A1"] = "Cost assumptions (yellow cells are inputs; change them and every total updates)"
wi["A1"].font = H
hdr = ["Input", "Low", "High", "Unit / source"]
for j, h in enumerate(hdr, 1):
    c = wi.cell(row=3, column=j, value=h); c.font = BOLD; c.fill = HDR
names = {}
for i, (k, v) in enumerate(S["cost_inputs"].items(), start=4):
    wi.cell(row=i, column=1, value=k)
    for j, sc in ((2, "low"), (3, "high")):
        c = wi.cell(row=i, column=j, value=v[sc]); c.font = BLUE; c.fill = YEL
        if abs(v[sc]) >= 1000:
            c.number_format = USD
    wi.cell(row=i, column=4, value=v["note"])
    names[k] = i
wi.column_dimensions["A"].width = 24
wi.column_dimensions["B"].width = 12
wi.column_dimensions["C"].width = 12
wi.column_dimensions["D"].width = 78


def ref(k, col):
    return f"Cost_Inputs!${col}${names[k]}"


# ------------------------------------------------------------------ Cost model
wc = wb.create_sheet("Cost_Model")
wc["A1"] = "First-year and steady-state cost of the MeridianTrack subscription"
wc["A1"].font = H
for j, h in enumerate(["Line", "Year 1 low", "Year 1 high", "Steady low", "Steady high"], 1):
    c = wc.cell(row=3, column=j, value=h); c.font = BOLD; c.fill = HDR
lines = [
    ("Subscription", lambda L: f"={ref('subscription', L)}", lambda L: f"={ref('subscription', L)}"),
    ("Setup engineering (ingestion, storage, query patterns)",
     lambda L: f"={ref('setup_hours', L)}*{ref('eng_rate', L)}", lambda L: "=0"),
    ("Pipeline maintenance",
     lambda L: f"={ref('maint_hours_per_week', L)}*{ref('maint_weeks_year1', L)}*{ref('eng_rate', L)}",
     lambda L: f"={ref('maint_hours_per_week', L)}*{ref('maint_weeks_steady', L)}*{ref('eng_rate', L)}"),
    ("Analyst time to use the data", lambda L: f"={ref('analyst_fte', L)}*{ref('analyst_cost', L)}",
     lambda L: f"={ref('analyst_fte', L)}*{ref('analyst_cost', L)}"),
    ("Head of analytics oversight", lambda L: f"={ref('head_fte', L)}*{ref('head_cost', L)}",
     lambda L: f"={ref('head_fte', L)}*{ref('head_cost', L)}"),
    ("Storage", lambda L: f"={ref('storage_gb', L)}*{ref('storage_rate', L)}*12",
     lambda L: f"={ref('storage_gb', L)}*{ref('storage_rate', L)}*12"),
    ("Compute and tooling", lambda L: f"={ref('compute_tooling', L)}", lambda L: f"={ref('compute_tooling', L)}"),
]
r0 = 4
for i, (name, y1, ss) in enumerate(lines):
    r = r0 + i
    wc.cell(row=r, column=1, value=name)
    wc.cell(row=r, column=2, value=y1("B")); wc.cell(row=r, column=3, value=y1("C"))
    wc.cell(row=r, column=4, value=ss("B")); wc.cell(row=r, column=5, value=ss("C"))
rl = r0 + len(lines) - 1
rt = rl + 1
wc.cell(row=rt, column=1, value="Total cost").font = BOLD
for j, L in enumerate("BCDE", 2):
    wc.cell(row=rt, column=j, value=f"=SUM({L}{r0}:{L}{rl})").font = BOLD
wc.cell(row=rt + 1, column=1, value="Internal cost on top of subscription")
for j, L in enumerate("BCDE", 2):
    wc.cell(row=rt + 1, column=j, value=f"={L}{rt}-{L}{r0}")
wc.cell(row=rt + 2, column=1, value="Internal cost as % of subscription")
for j, L in enumerate("BCDE", 2):
    c = wc.cell(row=rt + 2, column=j, value=f"={L}{rt + 1}/{L}{r0}"); c.number_format = "0%"
wc.cell(row=rt + 3, column=1, value="Total if MeridianTrack events replace the $80k event feed")
for j, L in enumerate("BCDE", 2):
    wc.cell(row=rt + 3, column=j, value=f"={L}{rt}+{ref('event_feed_offset', 'B')}")
wc.cell(row=rt + 4, column=1, value="Incremental data spend vs. today (subscription only, after swap)")
for j, L in enumerate("BCDE", 2):
    wc.cell(row=rt + 4, column=j, value=f"={L}{r0}+{ref('event_feed_offset', 'B')}")
for r in range(r0, rt + 5):
    for j in range(2, 6):
        c = wc.cell(row=r, column=j)
        if r != rt + 2:
            c.number_format = USD
wc.column_dimensions["A"].width = 58
for L in "BCDE":
    wc.column_dimensions[L].width = 14
COST_TOTAL_ROW = rt

# ------------------------------------------------------------------ Scale
ws = wb.create_sheet("Scale_Up")
sc = S["scale"]
ws["A1"] = "Data volume at full scale (inputs yellow)"; ws["A1"].font = H
rows = [
    ("Sample seconds", sc["sample_seconds"], None),
    ("Sample rows (player-frames)", sc["sample_rows"], None),
    ("CSV bytes per row (measured on sample)", sc["csv_bytes_per_row"], None),
    ("Parquet bytes per row (measured, zstd)", sc["parquet_bytes_per_row_sample"], None),
    ("Match minutes tracked", sc["match_minutes"], None),
    ("Entities per frame (22 players + ball)", sc["entities"], None),
    ("Frames per second", 10, None),
    ("Matches per season", sc["matches_per_season"], None),
    ("Seasons (current + 3 archive)", sc["seasons"], None),
    ("Parquet bytes per row assumed at scale", sc["parquet_bytes_per_row"], None),
    ("Raw XML size multiple of CSV", sc["raw_xml_multiple"], None),
    ("Rows per match", None, "=B7*60*B9*B8"),
    ("Rows per season", None, "=B14*B10"),
    ("Rows, 4 seasons", None, "=B14*B10*B11"),
    ("Parquet GB, 4 seasons", None, "=B16*B12/1e9"),
    ("CSV GB, 4 seasons", None, "=B16*B5/1e9"),
    ("Raw XML GB, 4 seasons", None, "=B18*B13"),
    ("Storage $ per year if all raw XML kept", None, "=B19*Cost_Inputs!$B$" + str(names["storage_rate"]) + "*12"),
]
for i, (lab, val, f) in enumerate(rows, start=3):
    ws.cell(row=i, column=1, value=lab)
    c = ws.cell(row=i, column=2, value=val if f is None else f)
    if f is None:
        c.font = BLUE; c.fill = YEL
    c.number_format = "#,##0.0" if f is None else "#,##0"
ws["B20"].number_format = USD
ws.column_dimensions["A"].width = 44
ws.column_dimensions["B"].width = 18

# ------------------------------------------------------------------ POC
wp = wb.create_sheet("POC_Passes")
wp["A1"] = "Proof of concept: our completed passes, metres forward vs. defenders bypassed"; wp["A1"].font = H
wp["A2"] = ("Goal-side counts come from tracking (analysis.py): opposing outfield players with x greater than the ball, "
            "at the pass's first and last frame. Metres forward and bypassed are formulas.")
cols = ["event_id", "passer", "receiver", "start_x", "start_y", "end_x", "end_y", "goal_side_before",
        "goal_side_after", "space_at_arrival_m", "pressure_on_passer_m", "Metres forward", "Pass length m",
        "Defenders bypassed"]
for j, h in enumerate(cols, 1):
    c = wp.cell(row=4, column=j, value=h); c.font = BOLD; c.fill = HDR
for i, p in enumerate(S["poc"], start=5):
    for j, k in enumerate(cols[:11], 1):
        c = wp.cell(row=i, column=j, value=p[k])
        if j >= 4:
            c.font = BLUE
    wp.cell(row=i, column=12, value=f"=F{i}-D{i}")
    wp.cell(row=i, column=13, value=f"=ROUND(SQRT((F{i}-D{i})^2+(G{i}-E{i})^2),1)")
    wp.cell(row=i, column=14, value=f"=H{i}-I{i}")
last = 4 + len(S["poc"])
wp.cell(row=last + 2, column=1, value="Rank correlation, metres forward vs. bypassed (Spearman)")
wp.cell(row=last + 2, column=12, value=f"=CORREL(_xlfn.RANK.AVG(L5:L{last},L5:L{last},1),_xlfn.RANK.AVG(N5:N{last},N5:N{last},1))")
wp.cell(row=last + 2, column=12).number_format = "0.00"
for j in range(1, 15):
    wp.column_dimensions[chr(64 + j)].width = 12 if j > 3 else 10
img = XLImage(str(ROOT / "outputs" / "poc_passes_defenders_bypassed.png"))
img.width, img.height = 720, 410
wp.add_image(img, f"A{last + 4}")

# ------------------------------------------------------------------ Robustness (static)
wr = wb.create_sheet("POC_Robustness")
wr["A1"] = "Defenders bypassed under different smoothing windows and goal-side buffers (static, from analysis.py)"
wr["A1"].font = H
rob = pd.read_csv(PROC / "poc_robustness.csv")
for j, h in enumerate(rob.columns, 1):
    c = wr.cell(row=3, column=j, value=h); c.font = BOLD; c.fill = HDR
for i, row in enumerate(rob.itertuples(index=False), start=4):
    for j, v in enumerate(row, 1):
        wr.cell(row=i, column=j, value=float(v) if isinstance(v, float) else int(v))
r = 4 + len(rob) + 1
for k, v in S["robustness"].items():
    wr.cell(row=r, column=1, value=k); wr.cell(row=r, column=2, value=str(v)); r += 1
for j in range(1, 12):
    wr.column_dimensions[chr(64 + j)].width = 16

# ------------------------------------------------------------------ QA (static)
wq = wb.create_sheet("Data_QA")
wq["A1"] = "Schema checks and data-quality findings (static, from analysis.py)"; wq["A1"].font = H
q = S["qa"]
qa_rows = [(k, str(v)) for k, v in S["schema_checks"].items()] + [
    ("Team A GK mean x / Team B GK mean x", f'{q["gk_mean_x"]["TEAM_A"]} / {q["gk_mean_x"]["TEAM_B"]}'),
    ("Team B shot E0012 ends at x", "52.5 (Team B's own end; dictionary says Team B attacks -x)"),
    ("Team B goal kick E0007 starts at x", f'{q["team_b_goal_kick_x"]} (Team A\'s goal; Team B GK sits near +44)'),
    ("Player jumps > 3 m in one frame (teleports)", f'{q["teleports_over_3m_per_frame"]} (max {q["teleport_max_m"]} m)'),
    ("Median speed, raw vs. 0.5 s smoothed (m/s)", f'{q["median_speed_raw"]} vs. {q["median_speed_smooth"]}'),
    ("Share of frames above 12 m/s before smoothing", f'{q["share_frames_over_sprint_cap_raw"]:.1%}'),
]
for i, (k, v) in enumerate(qa_rows, start=3):
    wq.cell(row=i, column=1, value=k); wq.cell(row=i, column=2, value=v)
wq.column_dimensions["A"].width = 48
wq.column_dimensions["B"].width = 70

# ------------------------------------------------------------------ Summary (first)
wsum = wb.create_sheet("Summary", 0)
wsum["A1"] = "Tracking data vendor evaluation: MeridianTrack (fictional vendor) subscription"; wsum["A1"].font = Font(bold=True, size=14)
wsum["A2"] = "Thomas Koetzner"
wsum["A4"] = "Recommendation"; wsum["A4"].font = BOLD
wsum["B4"] = ("Conditional buy. Do not sign at $240k as offered. Sign only with (1) a funded analyst/engineer, "
              "(2) a paid pilot that passes data-quality checks, (3) the $80k event feed replaced.")
wsum["B4"].alignment = Alignment(wrap_text=True)
items = [
    ("Year 1 total, low", f"=Cost_Model!B{COST_TOTAL_ROW}", S["cost"]["low"]["year1_total"]),
    ("Year 1 total, high", f"=Cost_Model!C{COST_TOTAL_ROW}", S["cost"]["high"]["year1_total"]),
    ("Steady-state total, low", f"=Cost_Model!D{COST_TOTAL_ROW}", S["cost"]["low"]["steady_total"]),
    ("Steady-state total, high", f"=Cost_Model!E{COST_TOTAL_ROW}", S["cost"]["high"]["steady_total"]),
    ("Year 1 low, net of event-feed swap", f"=Cost_Model!B{COST_TOTAL_ROW + 3}", S["cost"]["low"]["year1_net_of_event_swap"]),
    ("Year 1 high, net of event-feed swap", f"=Cost_Model!C{COST_TOTAL_ROW + 3}", S["cost"]["high"]["year1_net_of_event_swap"]),
    ("Parquet GB, 4 seasons", "=Scale_Up!B17", S["scale"]["parquet_gb_4_seasons"]),
    ("E0005 defenders bypassed", "=POC_Passes!N7", [p for p in S["poc"] if p["event_id"] == "E0005"][0]["defenders_bypassed"]),
]
for j, h in enumerate(["Output", "Workbook (formula)", "analysis.py", "Difference"], 1):
    c = wsum.cell(row=6, column=j, value=h); c.font = BOLD; c.fill = HDR
for i, (lab, f, py) in enumerate(items, start=7):
    wsum.cell(row=i, column=1, value=lab)
    wsum.cell(row=i, column=2, value=f).number_format = "#,##0.0"
    wsum.cell(row=i, column=3, value=py).number_format = "#,##0.0"
    wsum.cell(row=i, column=4, value=f"=B{i}-C{i}").number_format = "0.0000"
rlast = 6 + len(items)
wsum.cell(row=rlast + 2, column=1, value="Total absolute difference (should be 0.0000 at default inputs)").font = BOLD
wsum.cell(row=rlast + 2, column=4, value=f"=SUMPRODUCT(ABS(D7:D{rlast}))").number_format = "0.0000"
wsum.column_dimensions["A"].width = 40
wsum.column_dimensions["B"].width = 60
wsum.column_dimensions["C"].width = 14
wsum.column_dimensions["D"].width = 12

wb.save(ROOT / "analysis_workbook.xlsx")
print("wrote analysis_workbook.xlsx")

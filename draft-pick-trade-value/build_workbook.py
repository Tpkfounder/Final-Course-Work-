"""Builds analysis_workbook.xlsx from data/processed/. Valuations, options, surplus,
break-evens and sensitivity grids are live Excel formulas driven by Summary inputs."""
import json
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import ScatterChart, Reference, Series

ROOT = Path(__file__).resolve().parent
PROC = ROOT / "data" / "processed"
S = json.loads((PROC / "summary.json").read_text())

F = "Arial"
BLUE = Font(name=F, color="0000FF")
BLACK = Font(name=F)
GREEN = Font(name=F, color="008000")
BOLD = Font(name=F, bold=True)
TITLE = Font(name=F, bold=True, size=13)
NOTE = Font(name=F, italic=True, size=9, color="555555")
YELLOW = PatternFill("solid", start_color="FFFF00")
HEAD = PatternFill("solid", start_color="D9E1F2")
thin = Border(bottom=Side(style="thin", color="999999"))

wb = Workbook()
ws = wb.active
ws.title = "Summary"


def put(ws, ref, v, font=BLACK, fmt=None, fill=None):
    c = ws[ref]
    c.value = v
    c.font = font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    return c


def header(ws, row, labels, col=1):
    for i, l in enumerate(labels):
        c = ws.cell(row=row, column=col + i, value=l)
        c.font = BOLD
        c.fill = HEAD
        c.alignment = Alignment(wrap_text=True, vertical="center")


# ------------------------------------------------------------ Summary
put(ws, "A1", "NFL draft trade decision at pick #15", TITLE)
put(ws, "A2", "Blue = input you can change. Yellow = key assumption. Black = formula. Green = link to another sheet.", NOTE)

put(ws, "A4", "Curve parameters (fit in analysis.py)", BOLD)
put(ws, "A5", "a (value at pick 1)"); put(ws, "B5", S["params"]["a"], BLUE, "0.0000")
put(ws, "A6", "b (decay)"); put(ws, "B6", S["params"]["b"], BLUE, "0.00000")
put(ws, "A7", "c (stretch)"); put(ws, "B7", S["params"]["c"], BLUE, "0.0000")
put(ws, "C5", "V(p) = a * EXP(-b * (p-1)^c), in weighted career AV, mature classes 2000-2015", NOTE)

put(ws, "A9", "Assumptions", BOLD)
put(ws, "A10", "Discount rate, 2027 picks"); put(ws, "B10", S["base_r"], BLUE, "0.0%", YELLOW)
put(ws, "C10", "One year of delay for a contending team on a 2-3 year runway; see README", NOTE)
put(ws, "A11", "2027 R2 slot (trade partner)"); put(ws, "B11", 55, BLUE, "0", YELLOW)
put(ws, "A12", "2027 R4 slot (ours)"); put(ws, "B12", 115, BLUE, "0", YELLOW)
put(ws, "C11", "Scenario estimates; actual slot depends on 2026 finish", NOTE)

put(ws, "A14", "Pick values", BOLD)
header(ws, 15, ["Pick", "Slot", "Curve AV", "Present value AV", "JJ points", "Curve vs #15", "JJ vs #15"])
jj = {15: 1050, 26: 700, 55: 350, 9: 1350, 79: 195, 115: 64}
rows = [("#15 (hold)", "15", False, 15), ("#26 (Offer 1)", "26", False, 26), ("2027 R2 (Offer 1)", "=B11", True, 55),
        ("#9 (Offer 2)", "9", False, 9), ("#79 (Offer 2, given)", "79", False, 79), ("2027 R4 (Offer 2, given)", "=B12", True, 115)]
for i, (lab, slot, fut, j) in enumerate(rows):
    r = 16 + i
    put(ws, f"A{r}", lab)
    if slot.startswith("="):
        put(ws, f"B{r}", slot, BLACK, "0")
    else:
        put(ws, f"B{r}", int(slot), BLUE, "0")
    put(ws, f"C{r}", f"=$B$5*EXP(-$B$6*(B{r}-1)^$B$7)", BLACK, "0.00")
    put(ws, f"D{r}", f"=C{r}/(1+$B$10)" if fut else f"=C{r}", BLACK, "0.00")
    put(ws, f"E{r}", jj[j], BLUE, "#,##0")
    put(ws, f"F{r}", f"=C{r}/$C$16", BLACK, "0.00")
    put(ws, f"G{r}", f"=E{r}/$E$16", BLACK, "0.00")
put(ws, "A22", "JJ points for 2027 picks are face value at the estimated slot; the chart has no rule for future picks.", NOTE)

put(ws, "A24", "Expected-value comparison (AV, present value)", BOLD)
header(ws, 25, ["Option", "Value received", "Value given", "Net vs hold (surplus)", "Rank"])
put(ws, "A26", "Hold #15"); put(ws, "B26", "=D16"); put(ws, "C26", "=D16"); put(ws, "D26", "=0")
put(ws, "A27", "Offer 1: trade down to #26 + 2027 R2"); put(ws, "B27", "=D17+D18"); put(ws, "C27", "=D16"); put(ws, "D27", "=B27-C27")
put(ws, "A28", "Offer 2: trade up to #9"); put(ws, "B28", "=D19"); put(ws, "C28", "=D16+D20+D21"); put(ws, "D28", "=B28-C28")
for r in (26, 27, 28):
    for col in "BCD":
        ws[f"{col}{r}"].number_format = "0.00;(0.00);0.00"
        ws[f"{col}{r}"].font = BLACK
    put(ws, f"E{r}", f"=RANK(D{r},$D$26:$D$28)", BLACK, "0")
put(ws, "A29", "Recommendation"); put(ws, "B29", '=INDEX($A$26:$A$28,MATCH(MAX($D$26:$D$28),$D$26:$D$28,0))', BOLD)

put(ws, "A31", "Break-even, Offer 1 vs hold (the closer offer)", BOLD)
put(ws, "A32", "Gap today: V(#15) - V(#26)"); put(ws, "B32", "=C16-C17", BLACK, "0.00")
put(ws, "A33", "Discount rate that zeroes the surplus"); put(ws, "B33", "=C18/B32-1", BLACK, "0%")
put(ws, "A34", "Share of an average #55 the 2027 pick must be worth"); put(ws, "B34", "=B32/C18", BLACK, "0%")
put(ws, "A35", "Latest 2027 slot that still breaks even (at B10)")
put(ws, "B35", "=1+(LN($B$5/(B32*(1+$B$10)))/$B$6)^(1/$B$7)", BLACK, "0")
put(ws, "A36", "Premium over an average #15 the held player must carry"); put(ws, "B36", "=B27/C16-1", BLACK, "0%")
put(ws, "A37", "...i.e. he must play like an average pick #"); put(ws, "B37", "=1+(LN($B$5/B27)/$B$6)^(1/$B$7)", BLACK, "0.0")
put(ws, "A39", "Break-even, Offer 2 vs hold", BOLD)
put(ws, "A40", "AV the #9 player must deliver"); put(ws, "B40", "=C28", BLACK, "0.00")
put(ws, "A41", "Premium over an average #9 required"); put(ws, "B41", "=C28/C19-1", BLACK, "0%")
put(ws, "A42", "Premium required even if 2027 R4 is free"); put(ws, "B42", "=(C16+C20)/C19-1", BLACK, "0%")

put(ws, "A44", "Check vs analysis.py", BOLD)
put(ws, "A45", "Python: Offer 1 surplus"); put(ws, "B45", S["base"]["down_surplus"], BLUE, "0.0000")
put(ws, "A46", "Python: Offer 2 surplus"); put(ws, "B46", S["base"]["up_surplus"], BLUE, "0.0000")
put(ws, "A47", "Max abs gap (reads 0.0000 at default inputs)")
put(ws, "B47", "=MAX(ABS(D27-B45),ABS(D28-B46))", BLACK, "0.0000")

ws.column_dimensions["A"].width = 52
for col in "BCDEFG":
    ws.column_dimensions[col].width = 15
ws.freeze_panes = "A4"

# ------------------------------------------------------------ Curve
cv = wb.create_sheet("Curve")
curve = pd.read_csv(PROC / "pick_value_curve.csv")
put(cv, "A1", "Pick-value curve: raw means (2000-2015 classes, never-played = 0 AV) vs fitted curve", TITLE)
header(cv, 3, ["Pick", "Players", "Raw mean wAV", "11-pick moving avg", "Fitted (formula)", "Residual"])
for i, r in curve.iterrows():
    rr = 4 + i
    cv.cell(rr, 1, int(r.pick)).font = BLUE
    cv.cell(rr, 2, int(r.n_players)).font = BLUE
    c = cv.cell(rr, 3, float(r.raw_mean_av)); c.font = BLUE; c.number_format = "0.00"
    c = cv.cell(rr, 4, None if pd.isna(r.ma11) else float(r.ma11)); c.font = BLUE; c.number_format = "0.00"
    c = cv.cell(rr, 5, f"=Summary!$B$5*EXP(-Summary!$B$6*(A{rr}-1)^Summary!$B$7)"); c.font = GREEN; c.number_format = "0.00"
    c = cv.cell(rr, 6, f"=C{rr}-E{rr}"); c.number_format = "0.00"; c.font = BLACK
last = 3 + len(curve)
ch = ScatterChart()
ch.title = "Weighted career AV by pick"
ch.style = 13
ch.x_axis.title = "Overall pick"; ch.y_axis.title = "Weighted career AV"
xr = Reference(cv, min_col=1, min_row=4, max_row=last)
s1 = Series(Reference(cv, min_col=3, min_row=3, max_row=last), xr, title_from_data=True)
s1.marker.symbol = "circle"; s1.marker.size = 3; s1.graphicalProperties.line.noFill = True
s2 = Series(Reference(cv, min_col=5, min_row=3, max_row=last), xr, title_from_data=True)
s2.marker.symbol = "none"
ch.series.extend([s1, s2])
ch.roundedCorners = False
ch.legend.overlay = False
ch.title.overlay = False
ch.x_axis.title.overlay = False; ch.y_axis.title.overlay = False
ch.x_axis.delete = False; ch.y_axis.delete = False
ch.width, ch.height = 20, 10
cv.add_chart(ch, "H3")
for col, w in zip("ABCDEF", (8, 9, 14, 16, 16, 11)):
    cv.column_dimensions[col].width = w
cv.freeze_panes = "A4"

# ------------------------------------------------------------ Sensitivity (formulas)
se = wb.create_sheet("Sensitivity")
put(se, "A1", "Sensitivity (live formulas; driven by Summary curve and inputs)", TITLE)
put(se, "A3", "Surplus vs hold by discount rate", BOLD)
header(se, 4, ["Discount rate", "Offer 1 surplus", "Offer 2 surplus"])
for i, rt in enumerate([0, .10, .25, .50, 1.0, 2.0, 2.617]):
    r = 5 + i
    put(se, f"A{r}", rt, BLUE, "0%")
    put(se, f"B{r}", f"=Summary!$C$17+Summary!$C$18/(1+A{r})-Summary!$C$16", BLACK, "0.00;(0.00);0.00")
    put(se, f"C{r}", f"=Summary!$C$19-Summary!$C$16-Summary!$C$20-Summary!$C$21/(1+A{r})", BLACK, "0.00;(0.00);0.00")
put(se, "D11", "262% is the Offer 1 break-even rate", NOTE)

put(se, "A14", "Offer 1 surplus by 2027 R2 slot (rows) and discount rate (columns)", BOLD)
rates = [0, .10, .25, .50, 1.0]
slots = [35, 40, 45, 50, 55, 60, 64]
se.cell(15, 1, "Slot \\ rate").font = BOLD
for j, rt in enumerate(rates):
    c = se.cell(15, 2 + j, rt); c.font = BLUE; c.number_format = "0%"; c.fill = HEAD
for i, sl in enumerate(slots):
    r = 16 + i
    c = se.cell(r, 1, sl); c.font = BLUE; c.fill = HEAD
    for j in range(len(rates)):
        col = get_column_letter(2 + j)
        f = (f"=Summary!$C$17+Summary!$B$5*EXP(-Summary!$B$6*($A{r}-1)^Summary!$B$7)/(1+{col}$15)"
             f"-Summary!$C$16")
        c = se.cell(r, 2 + j, f); c.number_format = "0.00;(0.00);0.00"; c.font = BLACK

put(se, "A25", "Offer 1 surplus if the player taken at #15 beats an average #15 by X%", BOLD)
header(se, 26, ["Premium on #15 player", "Offer 1 surplus"])
for i, pr in enumerate([0, .10, .20, .30, .305, .40]):
    r = 27 + i
    put(se, f"A{r}", pr, BLUE, "0.0%")
    put(se, f"B{r}", f"=Summary!$D$17+Summary!$D$18-Summary!$C$16*(1+A{r})", BLACK, "0.00;(0.00);0.00")
put(se, "C31", "~30.5% premium zeroes it (he must play like an average #3 pick)", NOTE)
se.column_dimensions["A"].width = 24
for col in "BCDEF":
    se.column_dimensions[col].width = 15


# ------------------------------------------------------------ static tables
def static(name, csv, title, note, pct_cols=(), dec=2):
    sh = wb.create_sheet(name)
    put(sh, "A1", title, TITLE)
    put(sh, "A2", note, NOTE)
    d = pd.read_csv(PROC / csv)
    header(sh, 4, list(d.columns))
    for i, row in d.iterrows():
        for j, v in enumerate(row):
            c = sh.cell(5 + i, 1 + j, v)
            c.font = BLUE if not isinstance(v, str) else BLACK
            if isinstance(v, float):
                c.number_format = "0.0%" if d.columns[j] in pct_cols else "0." + "0" * dec
    sh.column_dimensions["A"].width = 52
    for j in range(2, len(d.columns) + 1):
        sh.column_dimensions[get_column_letter(j)].width = 15
    return sh


static("Curve forms", "curve_form_comparison.csv", "Functional forms compared (weighted least squares on per-pick means)",
       "Static output of analysis.py. Lowest AIC chosen; the 4-parameter version adds nothing.")
static("Robustness", "robustness_proxy_method.csv", "Proxy and smoothing robustness",
       "Static output of analysis.py. Surpluses at 25% discount rate, as a share of the #15 value under each variant.",
       pct_cols=("down_surplus_pct_of_15", "up_surplus_pct_of_15"), dec=3)
b = S["bootstrap"]
bsd = pd.DataFrame([{"statistic": k, "value": v} for k, v in b.items()])
bsd.to_csv(PROC / "bootstrap_summary.csv", index=False)
static("Bootstrap", "bootstrap_summary.csv", "Bootstrap by draft class (2,000 resamples of the 16 mature classes, refit each time)",
       "Static output of analysis.py, seed 9. Captures uncertainty in the curve, not in any single player's outcome.")
static("Hit rates", "hit_rates_by_band.csv", "Outcome rates by pick band (mature classes)",
       "Static output of analysis.py.", pct_cols=("P_5plus_starts", "P_probowl", "P_bust_av_lt_10"))
static("Positional", "positional_cuts.csv", "Positional cuts: edge rushers and QBs",
       "Static output of analysis.py. Small samples (16-47 players); read as direction, not precision.",
       pct_cols=("P_5plus_starts", "P_probowl", "P_bust_av_lt_10"))

# JJ pricing
jjs = wb.create_sheet("JJ pricing")
put(jjs, "A1", "How the counterparties likely price these offers (Jimmy Johnson chart)", TITLE)
put(jjs, "A2", "Reference only. Not our evaluation standard.", NOTE)
header(jjs, 4, ["Item", "JJ points"])
items = [("Offer 1: we give #15", "=Summary!E16"), ("Offer 1: we get #26", "=Summary!E17"),
         ("Offer 1: 2027 R2 at face (#55)", "=Summary!E18"), ("Offer 1: 2027 R2 at 'one round lower' (#87)", 155),
         ("Offer 1 net to us, face", "=B6+B7-B5"), ("Offer 1 net to us, market convention", "=B6+B8-B5"),
         ("Offer 2: we get #9", "=Summary!E19"), ("Offer 2: we give #15 + #79 + 2027 R4 (face)", "=Summary!E16+Summary!E20+Summary!E21"),
         ("Offer 2 net to us, face", "=B11-B12")]
for i, (lab, v) in enumerate(items):
    r = 5 + i
    put(jjs, f"A{r}", lab)
    c = put(jjs, f"B{r}", v, GREEN if isinstance(v, str) and "Summary" in v else (BLUE if not isinstance(v, str) else BLACK), "#,##0;(#,##0);0")
put(jjs, "A15", "On JJ both offers are close to even. JJ is far steeper than the empirical curve at the top,", NOTE)
put(jjs, "A16", "so a JJ-priced partner pays too much to move up and asks too little when it moves back.", NOTE)
jjs.column_dimensions["A"].width = 52; jjs.column_dimensions["B"].width = 14

wb.save(ROOT / "analysis_workbook.xlsx")
print("saved")

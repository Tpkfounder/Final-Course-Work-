"""Build analysis_workbook.xlsx from data/processed (run analysis.py first).

Every rate in the workbook is a live COUNTIFS formula over the Data sheet, driven by blue
input cells (outcome threshold, cohort criteria). The 'Python Check' sheet compares those
formulas against analysis.py's numbers.

Run:  python3 build_workbook.py   then recalculate (LibreOffice or open in Excel).
"""
import json
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent
d = pd.read_csv(ROOT / "data" / "processed" / "comparables_processed.csv")
S = json.loads((ROOT / "outputs" / "summary.json").read_text())
SUBJ = json.loads((ROOT / "data" / "hypothetical_pitcher.json").read_text())

F = "Arial"
BLUE = Font(name=F, color="0000FF", size=10)
BLACK = Font(name=F, size=10)
GREEN = Font(name=F, color="008000", size=10)
BOLD = Font(name=F, bold=True, size=10)
TITLE = Font(name=F, bold=True, size=13)
NOTE = Font(name=F, italic=True, size=9, color="555555")
HDR_FILL = PatternFill("solid", fgColor="D9E1F2")
KEY_FILL = PatternFill("solid", fgColor="FFFF00")
thin = Side(style="thin", color="BFBFBF")
BOX = Border(top=thin, bottom=thin, left=thin, right=thin)
PCT = "0.0%"

wb = Workbook()


def hdr(ws, row, labels, col=1):
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=col + i, value=lab)
        c.font = BOLD
        c.fill = HDR_FILL
        c.border = BOX
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")


def put(ws, ref, val, font=BLACK, fmt=None, fill=None):
    c = ws[ref]
    c.value = val
    c.font = font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    return c


# ------------------------------------------------------------------ Inputs
wi = wb.active
wi.title = "Inputs"
put(wi, "A1", "Inputs (blue cells are levers; change them and every rate updates)", TITLE)
put(wi, "A3", "Availability threshold: games started next season (GS_next >=)")
put(wi, "B3", S["settings"]["GS_AVAIL"], BLUE, fill=KEY_FILL)
put(wi, "A4", "z for 95% Wilson interval")
put(wi, "B4", 1.96, BLUE)
put(wi, "A6", "Notes", BOLD)
notes = [
    "Primary outcome: a pitcher counts as available in a season if he makes 25+ starts.",
    "Multi-year outcome: available in EVERY season of the window (no lost season).",
    "Valid threshold range is 20 to 33. Below 20 the year-to-year chain breaks, because "
    "the comparable file only holds seasons with 20+ starts.",
    "Outcome seasons 1994 (strike) and 2020 (60 games) are excluded through the elig columns.",
    "Cohort criteria live on the Cohorts sheet; sensitivity scenarios on the Sensitivity sheet.",
]
for i, n in enumerate(notes):
    put(wi, f"A{7 + i}", n, NOTE)
dv = DataValidation(type="whole", operator="between", formula1="20", formula2="33")
wi.add_data_validation(dv)
dv.add("B3")
wi.column_dimensions["A"].width = 70
wi.column_dimensions["B"].width = 10
THR = "Inputs!$B$3"
Z = "Inputs!$B$4"

# ------------------------------------------------------------------ Data
wd = wb.create_sheet("Data")
cols = ["playerID", "pitcher_name", "yearID", "age", "GS", "IP", "IP_prior (0 = none)",
        "IP_prior2 (0 = none/unknown)", "GS_next", "IP_next", "GS_next2", "GS_next3",
        "next_season_status", "elig1", "elig2", "elig3", "avail1", "avail2", "avail3",
        "outcome (1-yr)"]
hdr(wd, 1, cols)
N = len(d)
LAST = N + 1
for i, r in enumerate(d.itertuples(index=False), start=2):
    vals = [r.playerID, r.pitcher_name, int(r.yearID), int(r.age), int(r.GS), round(r.IP, 3),
            0 if pd.isna(r.IP_prior) else round(r.IP_prior, 3),
            0 if pd.isna(r.IP_prior2) else round(r.IP_prior2, 3),
            int(r.GS_next), round(r.IP_next, 1),
            None if pd.isna(r.GS_next2) else int(r.GS_next2),
            None if pd.isna(r.GS_next3) else int(r.GS_next3),
            r.next_season_status, int(bool(r.elig1)), int(bool(r.elig2)), int(bool(r.elig3))]
    for j, v in enumerate(vals, start=1):
        wd.cell(row=i, column=j, value=v)
    wd.cell(row=i, column=17, value=f"=IF(I{i}>={THR},1,0)")
    wd.cell(row=i, column=18, value=f"=IF(AND(Q{i}=1,N(K{i})>={THR}),1,0)")
    wd.cell(row=i, column=19, value=f"=IF(AND(R{i}=1,N(L{i})>={THR}),1,0)")
    wd.cell(row=i, column=20, value=f'=IF(M{i}="no_mlb_return","4 No MLB return",'
                                    f'IF(M{i}="gap_year","3 Missed season (returned later)",'
                                    f'IF(I{i}>={THR},"1 Available","2 Partial")))')
for col in range(1, 21):
    wd.column_dimensions[get_column_letter(col)].width = 12
wd.column_dimensions["B"].width = 20
wd.column_dimensions["M"].width = 15
wd.column_dimensions["T"].width = 26
wd.freeze_panes = "C2"
wd.auto_filter.ref = f"A1:T{LAST}"


def rng(col):
    return f"Data!${col}$2:${col}${LAST}"


AGE, YEAR, IP, IPP, IPP2 = rng("D"), rng("C"), rng("F"), rng("G"), rng("H")
GSN, GSN2, GSN3, IPN, STAT = rng("I"), rng("K"), rng("L"), rng("J"), rng("M")
ELIG = {1: rng("N"), 2: rng("O"), 3: rng("P")}
AV = {1: rng("Q"), 2: rng("R"), 3: rng("S")}
OUTC = rng("T")


def crit(sheet, row, c_agelo, c_agehi, c_floor, c_yrs, c_ylo, c_yhi):
    """COUNTIFS criteria pairs for a cohort defined by cells on `row`."""
    p = f"{sheet}" if sheet else ""
    a = lambda c: f"{p}${c}${row}" if not sheet else f"{sheet}!${c}${row}"
    return (f'{AGE},">="&{a(c_agelo)},{AGE},"<="&{a(c_agehi)},'
            f'{YEAR},">="&{a(c_ylo)},{YEAR},"<="&{a(c_yhi)},'
            f'{IP},">="&{a(c_floor)},'
            f'{IPP},IF({a(c_yrs)}>=2,">="&{a(c_floor)},">=0"),'
            f'{IPP2},IF({a(c_yrs)}>=3,">="&{a(c_floor)},">=0")')


# ------------------------------------------------------------------ Cohorts
wc = wb.create_sheet("Cohorts")
put(wc, "A1", "Comparison cohorts and base rates (outcome: 25+ GS in every season of the window)",
    TITLE)
put(wc, "A2", "Blue = inclusion criteria (editable). Rates are COUNTIFS over the Data sheet. "
    "Horizon h = available in each of the next h seasons.", NOTE)
heads = ["Key", "Cohort", "Age from", "Age to", "IP floor", "Heavy seasons required",
         "Season from", "Season to"]
for h in (1, 2, 3):
    heads += [f"{h}-yr n", f"{h}-yr available", f"{h}-yr rate", f"{h}-yr 95% low",
              f"{h}-yr 95% high"]
heads += ["Unique pitchers, 1-yr (analysis.py)"]
hdr(wc, 4, heads)
COH_ROW = {}
for i, (key, c) in enumerate(S["cohorts"].items()):
    r = 5 + i
    COH_ROW[key] = r
    cr = c["criteria"]
    put(wc, f"A{r}", key, BOLD)
    put(wc, f"B{r}", c["name"])
    for col, k in zip("CDEFGH", ["age_lo", "age_hi", "ip_min", "years_req", "yr_lo", "yr_hi"]):
        put(wc, f"{col}{r}", cr.get(k, 1990 if k == "yr_lo" else 2019), BLUE)
    cri = crit(None, r, "C", "D", "E", "F", "G", "H")
    for h in (1, 2, 3):
        base = 9 + (h - 1) * 5
        cn, ck, crt, clo, chi = [get_column_letter(base + j) for j in range(5)]
        put(wc, f"{cn}{r}", f"=COUNTIFS({cri},{ELIG[h]},1)")
        put(wc, f"{ck}{r}", f"=COUNTIFS({cri},{ELIG[h]},1,{AV[h]},1)")
        put(wc, f"{crt}{r}", f"=IF({cn}{r}=0,0,{ck}{r}/{cn}{r})", fmt=PCT)
        def w(sign):
            return (f"(({crt}{r}+{Z}^2/(2*{cn}{r})){sign}{Z}*SQRT({crt}{r}*(1-{crt}{r})/{cn}{r}"
                    f"+{Z}^2/(4*{cn}{r}^2)))/(1+{Z}^2/{cn}{r})")
        put(wc, f"{clo}{r}", f"=IF({cn}{r}=0,0,{w('-')})", fmt=PCT)
        put(wc, f"{chi}{r}", f"=IF({cn}{r}=0,0,{w('+')})", fmt=PCT)
    put(wc, f"X{r}", c["h1"]["pitchers"])
for col in range(1, 25):
    wc.column_dimensions[get_column_letter(col)].width = 10
wc.column_dimensions["B"].width = 44
wc.row_dimensions[4].height = 42
put(wc, "A10", "Inclusion criteria in words", BOLD)
words = [
    "REF: every starter-season (20+ GS) at age 29 to 33. Context only, not a comparison cohort.",
    "A: age 30 to 32 (subject is 31) and 200+ IP in the season. Single-season workload match.",
    "B: age 29 to 33 and 190+ IP in the season AND each of the two prior seasons. Matches the "
    "subject's sustained workload (201.7 to 218.3 IP in 2023 to 2025). Primary cohort.",
    "C: Cohort B limited to 2005 to 2018 seasons, closer to current pitcher usage.",
    "All cohorts: outcome seasons 1994 and 2020 excluded (shortened). 1-yr windows use target "
    "seasons through 2018; 3-yr windows through 2016.",
    "A pitcher can appear more than once (one row per qualifying season). The 'first qualifying "
    "season only' check in analysis.py gives nearly the same rates (see Python Check).",
]
for i, t in enumerate(words):
    put(wc, f"A{11 + i}", t, NOTE)

# ------------------------------------------------------------------ Outcome mix
wm = wb.create_sheet("Outcome Mix")
put(wm, "A1", "What happened the next season (1-yr window), by cohort", TITLE)
labels = ["1 Available", "2 Partial", "3 Missed season (returned later)", "4 No MLB return"]
hdr(wm, 3, ["Cohort"] + [l[2:] for l in labels] + ["Total", "Median IP next (analysis.py)"])
for i, key in enumerate(S["cohorts"]):
    r = 4 + i
    cr_row = COH_ROW[key]
    cri = crit("Cohorts", cr_row, "C", "D", "E", "F", "G", "H")
    put(wm, f"A{r}", f"=Cohorts!A{cr_row}", GREEN)
    for j, lab in enumerate(labels):
        col = get_column_letter(2 + j)
        put(wm, f"{col}{r}", f'=COUNTIFS({cri},{ELIG[1]},1,{OUTC},"{lab}")')
    put(wm, f"F{r}", f"=SUM(B{r}:E{r})")
    put(wm, f"G{r}", round(S["cohorts"][key]["median_IP_next"], 1))
for i, key in enumerate(S["cohorts"]):
    r = 10 + i
    put(wm, f"A{r}", f"=A{4 + i}", BLACK)
    for j in range(4):
        col = get_column_letter(2 + j)
        put(wm, f"{col}{r}", f"=IF($F{4 + i}=0,0,{col}{4 + i}/$F{4 + i})", fmt=PCT)
hdr(wm, 9, ["Share"] + [l[2:] for l in labels])
put(wm, "A15", "Partial = pitched in MLB but under the threshold. The data cannot say whether "
    "that was injury, ineffectiveness, a move to the bullpen or a demotion. Same for missed "
    "seasons and no return (retirement is included).", NOTE)
for col in "ABCDEFG":
    wm.column_dimensions[col].width = 18

# ------------------------------------------------------------------ Sensitivity
ws = wb.create_sheet("Sensitivity")
put(ws, "A1", "Sensitivity analysis", TITLE)
put(ws, "A3", "1. One criterion at a time (Cohort B, 1-yr rate). Each row is a full scenario; "
    "blue cells are its settings.", BOLD)
hdr(ws, 4, ["Scenario", "Age from", "Age to", "IP floor", "Heavy seasons", "Season from",
            "Season to", "GS threshold", "n", "Available", "Rate"])
b = S["cohorts"]["B"]["criteria"]
scen = [("Base (Cohort B, 25 GS)", {})]
scen += [("GS threshold 20", dict(gs=20)), ("GS threshold 30", dict(gs=30)),
         ("IP floor 180", dict(ip_min=180)), ("IP floor 210", dict(ip_min=210)),
         ("1 heavy season", dict(years_req=1)), ("3 heavy seasons", dict(years_req=3)),
         ("Age 31 only", dict(age_lo=31, age_hi=31)), ("Age 28 to 34", dict(age_lo=28, age_hi=34)),
         ("Seasons 1990+", dict()), ("Seasons 2005+", dict(yr_lo=2005))]
SC_ROW = {}
for i, (lab, ov) in enumerate(scen):
    r = 5 + i
    SC_ROW[lab] = r
    a = dict(b)
    a.setdefault("yr_lo", 1990)
    a.setdefault("yr_hi", 2019)
    a.update({k: v for k, v in ov.items() if k != "gs"})
    put(ws, f"A{r}", lab)
    for col, k in zip("BCDEFG", ["age_lo", "age_hi", "ip_min", "years_req", "yr_lo", "yr_hi"]):
        put(ws, f"{col}{r}", a[k], BLUE)
    if "gs" in ov:
        put(ws, f"H{r}", ov["gs"], BLUE)
    else:
        put(ws, f"H{r}", f"={THR}", GREEN)
    cri = crit(None, r, "B", "C", "D", "E", "F", "G")
    put(ws, f"I{r}", f"=COUNTIFS({cri},{ELIG[1]},1)")
    put(ws, f"J{r}", f'=COUNTIFS({cri},{ELIG[1]},1,{GSN},">="&H{r})')
    put(ws, f"K{r}", f"=IF(I{r}=0,0,J{r}/I{r})", fmt=PCT)

r0 = 5 + len(scen) + 1
put(ws, f"A{r0}", "Swing by criterion (sorted by hand from the run; biggest first)", BOLD)
hdr(ws, r0 + 1, ["Criterion", "Low end", "High end", "Swing (points)"])
pairs = [("Outcome: GS threshold 20 to 30", "GS threshold 20", "GS threshold 30"),
         ("Cohort: IP floor 180 to 210", "IP floor 180", "IP floor 210"),
         ("Cohort: 1 to 3 heavy seasons", "1 heavy season", "3 heavy seasons"),
         ("Cohort: age 31 only to 28 to 34", "Age 31 only", "Age 28 to 34"),
         ("Cohort: era 1990+ to 2005+", "Seasons 1990+", "Seasons 2005+")]
for i, (lab, lo, hi) in enumerate(pairs):
    r = r0 + 2 + i
    put(ws, f"A{r}", lab)
    put(ws, f"B{r}", f"=MIN(K{SC_ROW[lo]},K{SC_ROW[hi]})", fmt=PCT)
    put(ws, f"C{r}", f"=MAX(K{SC_ROW[lo]},K{SC_ROW[hi]})", fmt=PCT)
    put(ws, f"D{r}", f"=C{r}-B{r}", fmt=PCT)
put(ws, f"A{r0 + 8}", "Reading: the outcome definition moves the rate most. The cohort choices "
    "(age, era, number of heavy seasons) barely move it once workload is matched.", NOTE)

# Sweep of the largest mover
r1 = r0 + 10
put(ws, f"A{r1}", "2. Sweep of the largest mover: next-season GS threshold, every cohort", BOLD)
sweep_heads = ["GS threshold"]
for key in S["cohorts"]:
    sweep_heads += [f"{key} 1-yr", f"{key} 3-yr"]
hdr(ws, r1 + 1, sweep_heads)
SWEEP_ROW = {}
for i, thr in enumerate(range(20, 33)):
    r = r1 + 2 + i
    SWEEP_ROW[thr] = r
    put(ws, f"A{r}", thr, BLUE)
    for j, key in enumerate(S["cohorts"]):
        cr_row = COH_ROW[key]
        cri = crit("Cohorts", cr_row, "C", "D", "E", "F", "G", "H")
        c1 = get_column_letter(2 + 2 * j)
        c3 = get_column_letter(3 + 2 * j)
        put(ws, f"{c1}{r}", f'=COUNTIFS({cri},{ELIG[1]},1,{GSN},">="&$A{r})/'
                            f'COUNTIFS({cri},{ELIG[1]},1)', fmt=PCT)
        put(ws, f"{c3}{r}", f'=COUNTIFS({cri},{ELIG[3]},1,{GSN},">="&$A{r},{GSN2},">="&$A{r},'
                            f'{GSN3},">="&$A{r})/COUNTIFS({cri},{ELIG[3]},1)', fmt=PCT)

# IP floor sweep (largest cohort-side criterion)
r2 = r1 + 2 + 13 + 1
put(ws, f"A{r2}", "3. Sweep of the largest cohort criterion: IP floor (Cohort B otherwise), "
    "at the Inputs GS threshold", BOLD)
hdr(ws, r2 + 1, ["IP floor", "n (1-yr)", "1-yr rate", "n (3-yr)", "3-yr rate"])
IPF_ROW = {}
for i, fl in enumerate(range(170, 230, 10)):
    r = r2 + 2 + i
    IPF_ROW[fl] = r
    put(ws, f"A{r}", fl, BLUE)
    cr_row = COH_ROW["B"]
    cri = (f'{AGE},">="&Cohorts!$C${cr_row},{AGE},"<="&Cohorts!$D${cr_row},'
           f'{YEAR},">="&Cohorts!$G${cr_row},{YEAR},"<="&Cohorts!$H${cr_row},'
           f'{IP},">="&$A{r},{IPP},">="&$A{r},{IPP2},">="&$A{r}')
    put(ws, f"B{r}", f"=COUNTIFS({cri},{ELIG[1]},1)")
    put(ws, f"C{r}", f"=IF(B{r}=0,0,COUNTIFS({cri},{ELIG[1]},1,{AV[1]},1)/B{r})", fmt=PCT)
    put(ws, f"D{r}", f"=COUNTIFS({cri},{ELIG[3]},1)")
    put(ws, f"E{r}", f"=IF(D{r}=0,0,COUNTIFS({cri},{ELIG[3]},1,{AV[3]},1)/D{r})", fmt=PCT)
put(ws, f"A{r2 + 9}", "Reading: a higher workload bar gives a HIGHER rate, on a smaller sample. "
    "Heavy past workload marks durable pitchers; it is not a warning sign by itself.", NOTE)

# Alternative outcome definitions
r3 = r2 + 11
put(ws, f"A{r3}", "4. Alternative outcome definitions (1-yr)", BOLD)
hdr(ws, r3 + 1, ["Cohort", "GS >= Inputs", "IP_next >= 150", "IP_next >= 180",
                 "GS >= Inputs AND IP >= 150", "Any MLB appearance"])
ALT_ROW = {}
for i, key in enumerate(S["cohorts"]):
    r = r3 + 2 + i
    ALT_ROW[key] = r
    cr_row = COH_ROW[key]
    cri = crit("Cohorts", cr_row, "C", "D", "E", "F", "G", "H")
    den = f"COUNTIFS({cri},{ELIG[1]},1)"
    put(ws, f"A{r}", f"=Cohorts!A{cr_row}", GREEN)
    put(ws, f"B{r}", f'=COUNTIFS({cri},{ELIG[1]},1,{AV[1]},1)/{den}', fmt=PCT)
    put(ws, f"C{r}", f'=COUNTIFS({cri},{ELIG[1]},1,{IPN},">=150")/{den}', fmt=PCT)
    put(ws, f"D{r}", f'=COUNTIFS({cri},{ELIG[1]},1,{IPN},">=180")/{den}', fmt=PCT)
    put(ws, f"E{r}", f'=COUNTIFS({cri},{ELIG[1]},1,{AV[1]},1,{IPN},">=150")/{den}', fmt=PCT)
    put(ws, f"F{r}", f'=COUNTIFS({cri},{ELIG[1]},1,{STAT},"played_mlb")/{den}', fmt=PCT)
ws.column_dimensions["A"].width = 34
for col in "BCDEFGHIJK":
    ws.column_dimensions[col].width = 12

# ------------------------------------------------------------------ Subject
wsu = wb.create_sheet("Subject")
put(wsu, "A1", "Subject: hypothetical composite starting pitcher", TITLE)
put(wsu, "A2", "Only the workload profile below is used, to choose the comparison cohorts.", NOTE)
hdr(wsu, 4, ["Season", "Age", "GS", "IP"])
for i, r in enumerate(SUBJ["recent_seasons"]):
    rr = 5 + i
    for col, v in zip("ABCD", [r["season"], r["age"], r["GS"], r["IP"]]):
        put(wsu, f"{col}{rr}", v, BLUE)
last = 4 + len(SUBJ["recent_seasons"])
put(wsu, "A13", "Profile used for matching", BOLD)
put(wsu, "A14", "Age in most recent season")
put(wsu, "B14", f"=B{last}")
put(wsu, "A15", "Lowest IP, last three seasons")
put(wsu, "B15", f"=MIN(D{last - 2}:D{last})", fmt="0.0")
put(wsu, "A16", "Fewest GS, last three seasons")
put(wsu, "B16", f"=MIN(C{last - 2}:C{last})")
put(wsu, "A17", "Total IP, last three seasons")
put(wsu, "B17", f"=SUM(D{last - 2}:D{last})", fmt="0.0")
wsu.column_dimensions["A"].width = 32

# ------------------------------------------------------------------ Summary (first tab)
sm = wb.create_sheet("Summary", 0)
put(sm, "A1", "Durability risk of a starting pitcher extension. Summary", TITLE)
put(sm, "A2", "Base rates for comparable pitchers. NOT a prediction or a medical judgment for "
    "the subject.", NOTE)
hdr(sm, 4, ["Cohort", "n (1-yr)", "1 season", "2 straight", "3 straight", "3-yr 95% low",
            "3-yr 95% high"])
for i, key in enumerate(S["cohorts"]):
    r = 5 + i
    cr = COH_ROW[key]
    put(sm, f"A{r}", f"=Cohorts!B{cr}", GREEN)
    put(sm, f"B{r}", f"=Cohorts!I{cr}", GREEN)
    put(sm, f"C{r}", f"=Cohorts!K{cr}", GREEN, PCT)
    put(sm, f"D{r}", f"=Cohorts!P{cr}", GREEN, PCT)
    put(sm, f"E{r}", f"=Cohorts!U{cr}", GREEN, PCT)
    put(sm, f"F{r}", f"=Cohorts!V{cr}", GREEN, PCT)
    put(sm, f"G{r}", f"=Cohorts!W{cr}", GREEN, PCT)
put(sm, "A10", "Range across comparison cohorts A to C", BOLD)
put(sm, "A11", "Available next season")
put(sm, "B11", "=MIN(C6:C8)", fmt=PCT, fill=KEY_FILL)
put(sm, "C11", "=MAX(C6:C8)", fmt=PCT, fill=KEY_FILL)
put(sm, "A12", "Available all of the next three seasons")
put(sm, "B12", "=MIN(E6:E8)", fmt=PCT, fill=KEY_FILL)
put(sm, "C12", "=MAX(E6:E8)", fmt=PCT, fill=KEY_FILL)
put(sm, "A13", "Same-age starters with no workload filter (REF), next season")
put(sm, "B13", "=C5", fmt=PCT)
put(sm, "A15", "Sensitivity: Cohort B next-season rate as the threshold moves 20 to 30 GS")
put(sm, "B15", f"=Sensitivity!K{SC_ROW['GS threshold 20']}", GREEN, PCT)
put(sm, "C15", f"=Sensitivity!K{SC_ROW['GS threshold 30']}", GREEN, PCT)
put(sm, "A16", "Sensitivity: Cohort B three-year rate as the threshold moves 20 to 30 GS")
B3COL = get_column_letter(3 + 2 * list(S["cohorts"]).index("B"))   # Cohort B 3-yr sweep column
put(sm, "B16", f"=Sensitivity!{B3COL}{SWEEP_ROW[20]}", GREEN, PCT)
put(sm, "C16", f"=Sensitivity!{B3COL}{SWEEP_ROW[30]}", GREEN, PCT)
put(sm, "A18", "Sheets: Inputs (levers) | Cohorts | Outcome Mix | Sensitivity | Subject | Data | "
    "Python Check", NOTE)
put(sm, "A19", "Color key: blue = input, black = formula, green = link to another sheet, "
    "yellow = headline result.", NOTE)
sm.column_dimensions["A"].width = 62
for col in "BCDEFG":
    sm.column_dimensions[col].width = 12

# ------------------------------------------------------------------ Python Check
pc = wb.create_sheet("Python Check")
put(pc, "A1", "Workbook formulas vs analysis.py (valid at the default inputs: 25 GS, z = 1.96)",
    TITLE)
hdr(pc, 3, ["Item", "Workbook", "analysis.py", "Abs diff"])
checks = []
for key in S["cohorts"]:
    cr = COH_ROW[key]
    for h, col in zip((1, 2, 3), ("K", "P", "U")):
        checks.append((f"{key} {h}-yr rate", f"=Cohorts!{col}{cr}", S["cohorts"][key][f"h{h}"]["rate"]))
    checks.append((f"{key} 1-yr n", f"=Cohorts!I{cr}", S["cohorts"][key]["h1"]["n"]))
    checks.append((f"{key} 3-yr 95% low", f"=Cohorts!V{cr}", S["cohorts"][key]["h3"]["lo"]))
sw = {r["gs_threshold"]: r for r in S["sweep"]}
for thr in (20, 25, 30):
    checks.append((f"B 3-yr rate at GS {thr}",
                   f"=Sensitivity!{B3COL}{SWEEP_ROW[thr]}", sw[thr]["B_3yr"]))
for a in S["alt_outcomes"]:
    checks.append((f"{a['cohort']} IP_next>=150", f"=Sensitivity!C{ALT_ROW[a['cohort']]}", a["ip150"]))
for i, (lab, f, v) in enumerate(checks):
    r = 4 + i
    put(pc, f"A{r}", lab)
    put(pc, f"B{r}", f, GREEN, "0.0000")
    put(pc, f"C{r}", v, BLUE, "0.0000")
    put(pc, f"D{r}", f"=ABS(B{r}-C{r})", fmt="0.0000")
end = 3 + len(checks)
put(pc, f"A{end + 2}", "Largest difference", BOLD)
put(pc, f"B{end + 2}", f"=MAX(D4:D{end})", fmt="0.000000")
put(pc, f"A{end + 3}", "All match (within 1e-9)?", BOLD)
put(pc, f"B{end + 3}", f'=IF(B{end + 2}<1E-9,"YES","NO")')
put(pc, f"A{end + 5}", "First qualifying season per pitcher only (repeat-counting check, "
    "analysis.py):", BOLD)
for i, key in enumerate(S["cohorts"]):
    fo = S["cohorts"][key]["first_only"]
    put(pc, f"A{end + 6 + i}", f"{key}: {fo['rate']:.1%} of {fo['n']} pitchers "
        f"(all rows: {S['cohorts'][key]['h1']['rate']:.1%})")
pc.column_dimensions["A"].width = 46
for col in "BCD":
    pc.column_dimensions[col].width = 14

out = ROOT / "analysis_workbook.xlsx"
wb.save(out)
print("saved", out, "checks:", len(checks))

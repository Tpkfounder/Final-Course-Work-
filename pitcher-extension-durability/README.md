# Pitcher Extension Durability: Guarantee What the Base Rates Support

*Prepared as an analyst engagement for Fairfield Sports Group. The one-page decision memo is [`decision_memo.docx`](decision_memo.docx), addressed to the Front Office, Fairfield Sports Group Baseball Club (December 2026).*

**Question:** a club is negotiating a multi-year extension with a 31-year-old starting pitcher who has thrown 200+ innings in each of the last three seasons. How likely is he to stay available, and how should that shape the contract?

**Answer:** among comparable workhorse starters since 1990, about **76% to 79%** made 25+ starts the next season, but only **37% to 44%** did it three seasons in a row. Next year is likely. Three straight years is closer to a coin flip. I recommended guaranteeing three years and making years four and five vesting options tied to starts.

The pitcher here is a **hypothetical composite**, not a real player (`data/hypothetical_pitcher.json`). Only his workload profile is used, to choose the comparison groups. These are base rates for similar pitcher-seasons, not a medical forecast for any individual.

![Availability by horizon](outputs/availability_by_horizon.png)

## Results

| Cohort | n (1 yr) | Available next season | Available 3 straight seasons |
|---|---|---|---|
| A: age 30 to 32, 200+ IP that season | 210 | 75.7% (95% CI 69.5 to 81.0) | 37.2% (30.5 to 44.4), n = 183 |
| **B: age 29 to 33, 190+ IP three straight seasons (primary)** | 159 | **79.2% (72.3 to 84.8)** | **40.3% (32.5 to 48.6), n = 139** |
| C: Cohort B, 2005 to 2018 seasons only | 90 | 78.9% (69.4 to 86.0) | 44.0% (33.9 to 54.7), n = 84 |
| Context: all starters age 29 to 33 | 1,021 | 60.3% | 24.4%, n = 880 |

Intervals are Wilson 95% intervals.

## Method

**Availability:** a pitcher is available in a season if he makes **25 or more starts**. That is about 80% of a full turn, so one short injured-list stint still counts and a long one does not. It is also easy to write into a contract as a vesting trigger, so the analysis and the recommendation use the same measure. The multi-year outcome means available in every season of the window.

**Cohorts:** matched on age and workload. Cohort B (age 29 to 33, 190+ IP in the season and each of the two before it) is the primary match for a pitcher with three straight heavy seasons. Each window only uses full outcome seasons inside the data, so the strike year (1994) and the 60-game 2020 season are excluded as outcomes. Counting only each pitcher's first qualifying season gives nearly the same rates (B: 79.3%), so a few repeat workhorses are not driving the result.

**Sensitivity** (one criterion at a time, Cohort B, next-season rate, base 79.2%):

| Criterion moved through its defensible range | Rate range | Swing |
|---|---|---|
| **Outcome: 20 to 30 starts counts as available** | 84.3% to 66.0% | **18.2 points** |
| Cohort: IP floor 180 to 210 | 75.8% (n = 227) to 89.1% (n = 55) | 13.3 points |
| Cohort: 1 to 3 consecutive heavy seasons | 74.9% to 79.2% | 4.4 points |
| Cohort: age 31 only to age 28 to 34 | 83.3% (n = 36) to 81.6% (n = 228) | 1.8 points |
| Cohort: 1990+ to 2005+ | 79.2% to 78.9% | 0.4 points |

| Starts threshold | 20 | 22 | 25 | 28 | 30 | 32 |
|---|---|---|---|---|---|---|
| Next season | 84.3% | 83.0% | 79.2% | 71.7% | 66.0% | 54.7% |
| 3 straight seasons | 49.6% | 44.6% | 40.3% | 33.1% | 29.5% | 18.0% |

The rate depends most on how strictly "available" is defined, not on which pitchers count as comparable. Once workload is matched, age and era barely matter. The conclusion holds across every setting I tried: next season is likely, three uninterrupted seasons are not.

## Limitations

- **Survivorship.** Only 173 of 1,092 age 29 to 33 starter-seasons (15.8%) clear the three-year 190 IP bar. Pitchers who broke down earlier never enter. That is the right comparison for a pitcher who also cleared the bar, but these rates would overstate availability for a pitcher without that history.
- **A higher workload bar gives a higher rate.** That is selection (durable pitchers are the ones who pile up innings), not evidence that heavy use protects an arm.
- **Cause is invisible.** The data cannot tell injury from ineffectiveness, a move to the bullpen, or retirement. Any season under 25 starts counts as not available.
- **Missed seasons end the chain.** A pitcher who misses a year and comes back (common after elbow surgery) counts as a failure in the three-year rate.

## Data

**Lahman Baseball Database** (Sean Lahman / SABR, CC BY-SA 3.0), Pitching and People tables, read through the `cdalzell/Lahman` package data. `fetch_data.py` builds one row per pitcher-season, 1990 to 2020, for starters with 20+ starts aged 22 to 40 (3,460 rows), with that pitcher's prior-season and next-season workload attached. Age uses the July 1 convention.

| Column | Meaning |
|---|---|
| `playerID`, `pitcher_name`, `yearID`, `age` | Pitcher-season |
| `IP`, `GS`, `G`, `BFP`, `W`, `L`, `SO`, `BB`, `HR`, `ERA`, `stints` | Season totals (all teams combined) |
| `IP_prior`, `GS_prior`, `BFP_prior` | Previous season |
| `IP_next`, `GS_next`, `G_next`, `BFP_next` | Following season (0 if he did not pitch) |
| `next_season_status` | `played_mlb`, `gap_year` (missed a year, returned later) or `no_mlb_return` |

`data/processed/comparables_processed.csv` is the same table with the cohort flags added. It is derived from Lahman and shared under the same CC BY-SA 3.0 license.

## Reproduce

```
pip install -r requirements.txt
python fetch_data.py      # downloads Lahman tables, writes data/raw/pitcher_comparable_seasons.csv
python analysis.py        # writes data/processed/ and outputs/
python build_workbook.py  # optional: formula workbook
```

No randomness. A fresh run on the public Lahman data reproduces `outputs/summary.json` and every processed table exactly.

The workbook rebuilds every rate a second way, with COUNTIFS formulas. Its `Python Check` tab compares 27 figures against `analysis.py` (largest difference: 0). `Inputs!B3` sets the starts threshold, and every rate updates.

## Files

| File | Contents |
|---|---|
| `decision_memo.docx` | One-page decision memo |
| `fetch_data.py` | Builds the comparison file from Lahman |
| `analysis.py` | Data checks, cohorts, rates, sensitivity, chart, `outputs/summary.json` |
| `data/hypothetical_pitcher.json` | The hypothetical pitcher's recent workload |
| `build_workbook.py`, `analysis_workbook.xlsx` | Formula workbook (Summary, Inputs, Data, Cohorts, Outcome Mix, Sensitivity, Subject, Python Check) |
| `data/processed/` | Cohort rates, sensitivity tables, alternative outcomes |
| `outputs/` | Chart, summary and run log |

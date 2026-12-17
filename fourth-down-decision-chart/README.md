# Fourth-Down Decision Chart: What a Conservative Chart Costs

*Prepared as an analyst engagement for Fairfield Sports Group. The one-page decision memo is [`decision_memo.docx`](decision_memo.docx), addressed to the Head Coach and Ownership, Fairfield Sports Group (November 2026). The memo was written on the August 2026 data, so it says the charts disagree on 32 of 92 fourth downs. The fresh run below gives 33.*

**Question:** an NFL team's sideline fourth-down chart punts on every fourth down in its own territory, even fourth and one, and kicks inside the opponent's 35 on anything longer than a yard. What is that chart costing in wins, and what should replace it?

**Answer:** following the old chart instead of the new one costs about **0.66 wins per 17-game season** (range 0.4 to 0.75). The two charts disagree on about 33 of the 92 fourth downs a team faces in a season. The new chart comes down to four rules:

- Go for it on fourth and 1 anywhere on the field.
- Go for it on fourth and 5 or less from your own 40 to the goal line.
- Kick on 6 or more yards to go inside the opponent's 40. Field goal range reaches the opponent's 45, a 63-yard kick.
- Punt on 3 or more yards to go in your own end.

![Fourth-down chart](outputs/fourth_down_chart.png)

Lower case, striped cells are close calls: the edge is under half a win-probability point, or the call does not survive every robustness check. Those are the coach's judgment.

## Where the 0.66 wins come from

| Change (old chart -> new chart) | Plays per season | Wins per season |
|---|---|---|
| Punt -> go for it | about 16 | 0.35 |
| Field goal -> go for it | about 13 | 0.24 |
| Punt -> field goal | about 4 | 0.07 |

**Range:**
- Bootstrap, 100 refits resampling games: 0.57 to 0.73.
- If true go-for-it success rates are 5 points lower than observed (teams pick their spots): 0.44.
- Counting only cells that are not close calls: 0.59.
- I report **0.4 to 0.75** to cover all of these.

For context, the league's actual 2022 to 2025 decisions trail the new chart by 0.36 wins a season. The old chart is more conservative than the average NFL team already is. Perfect play-by-play decisions (no chart) would be worth 0.82 over the old chart.

## Method

**Objective: win probability.** The question is about wins, so every option is valued by the win probability (WP) of the state it leads to. When expected points and WP disagree, WP is right, because a field goal and a touchdown are worth different amounts depending on score and clock. As a check I rebuilt the chart on expected points. It picks the same call in 92% of states, weighted by how often teams face them.

**WP model.** A gradient-boosted model fit to nflverse's published `wp` on 62,208 first-down snaps (score, clock, yard line, distance, timeouts, home, second-half kickoff). Score and field position are forced to move WP the right way. On 20% of games held out, it matches nflverse WP within 1.6 points (RMSE). I checked the states each action leads to against what actually happened on the next snap:

| After | Model WP | Actual next-snap WP | n |
|---|---|---|---|
| Punt | 0.447 | 0.446 | 6,558 |
| Made field goal | 0.549 | 0.551 | 2,496 |
| Failed go-for-it | 0.365 | 0.364 | 646 |
| Converted go-for-it (no TD) | 0.507 | 0.502 | 840 |

**Valuing each option** at yard line `yl` and `ytg` to go:
- **Go:** `p_conv x WP(converted) + (1 - p_conv) x WP(opponent's ball at the spot)`. A conversion gains 6.6 yards past the sticks on average. A goal-to-go conversion is a touchdown.
- **Field goal:** `p_make x WP(+3, opponent receives) + (1 - p_make) x WP(opponent's ball at the kick spot)`. No attempts past 63 yards.
- **Punt:** WP with the opponent at its average drive start after a punt from that spot.

Each state is averaged over 400 real game situations (quarters 1 to 3, score within 8). Each chart cell takes the call that wins at the most states inside it.

**Inputs from the data:**

| Yards to go | 4th-down tries | 4th-down rate | 3rd-down rate | Rate used |
|---|---|---|---|---|
| 1 | 1,196 | 69.8% | 70.4% | 69.8% |
| 2 | 439 | 58.5% | 57.8% | 58.5% |
| 3 | 315 | 53.7% | 51.1% | 53.3% |
| 4 | 227 | 51.1% | 49.0% | 50.7% |
| 5 | 184 | 51.6% | 43.2% | 49.8% |
| 6 | 106 | 37.7% | 42.3% | 39.2% |
| 8 | 81 | 25.9% | 32.8% | 28.6% |
| 9 | 40 | 17.5% | 30.8% | 27.7% |

- **Sparse data.** Fourth-down tries thin out fast past 5 yards (40 tries at 4th and 9), and teams choose which ones to try. I shrink each fourth-down rate toward the third-down rate at the same distance (weight of 50 attempts), then force rates to fall as distance grows. Third down is a large, unselected sample of the same play, and the two rates match closely where both are well sampled (70% vs 70% at 1 yard).
- **Field goals:** logistic regression on kick distance, 4,518 kicks. Raw make rates: 97% from 25 to 29 yards, 84% from 40 to 44, 74% from 50 to 54, 48% from 60 to 64.
- **Punts:** average opponent starting spot in 5-yard bands of the punt spot.

**Close calls.** A cell is marked close if the edge is under half a WP point, under 75% of its states agree, the call holds in under 80% of bootstrap refits, or it flips when conversion rates are cut 5 points. 30 of 156 cells are close. The most model-dependent call is **4th and 2 in your own territory: lean go**. Calls that never move under any check: go on 4th and 1 everywhere, go on 4th and 2 to 3 from your own 40 to the opponent's 6, field goal on 8+ inside the opponent's 40, punt on 8+ in your own territory.

**Late-game check** (`late_game_check.py`). In the 4th quarter with 6 to 10 minutes left, trailing by 4 or 7, go-for-it rises from 51% of states to 78% to 82%. Tied or leading, field goals rise instead. These became the "switch off the chart" rules at the bottom of the chart.

## Limitations

- **In-sample.** The new chart is built and scored on the same seasons. The bootstrap and the 5-point haircut are there to keep that honest.
- **A model of a model.** WP comes from a surrogate of nflverse's WP model, so any bias in nflverse's model carries through. Its error (about 1.6 points per state) is mostly noise that averages out over 33 decisions.
- **League-average team.** No team-specific kicker, offense or defense.
- **Chart followed strictly.** The cost compares two charts, not what any real coach actually did.

## Data

**nflverse play-by-play** (https://github.com/nflverse/nflverse-data), 2022 to 2025, regular season and playoffs. `fetch_data.py` downloads it and keeps every run, pass, punt, field goal, kneel and spike with a down and valid EP and WP: 155,576 plays, 16,298 of them fourth downs. Raw data is not stored in this repo.

The analysis was first run on an August 2026 copy of this data. The results here are from a fresh December 2026 download. nflverse has since revised its expected-points values and reclassified 3 plays. The headline did not change (0.659 vs 0.660 wins per season). Two cells that were already close calls flipped: own 10-14 on 4th and 3 (punt to go) and opponent 11-15 on 4th and 6-7 (field goal to go).

## Reproduce

```
pip install -r requirements.txt
python fetch_data.py        # downloads about 80 MB, writes data/processed/pbp_clean.csv.gz
python analysis.py          # about 5 minutes (100 bootstrap refits, seed 8); N_BOOT=0 for a fast run
python late_game_check.py
python make_chart.py
python build_workbook.py    # optional: formula workbook
```

In `analysis_workbook.xlsx`, the expected-value grid, recommendations and season cost are live formulas. `Summary!B4` lowers every conversion rate (set it to 5% to reproduce the 0.44 low case), and `Summary!B14` checks the workbook against `analysis.py` (reads 0).

## Files

| File | Contents |
|---|---|
| `decision_memo.docx` | One-page decision memo |
| `fetch_data.py` | Downloads and filters the play-by-play |
| `analysis.py` | WP model, inputs, expected-value grid, smoothing, bootstrap, cost of the old chart |
| `late_game_check.py` | Rebuilds the grid for 4th-quarter score states |
| `make_chart.py` | Draws the one-page chart |
| `build_workbook.py`, `analysis_workbook.xlsx` | Formula workbook (EV grid, chart, cost, sample sizes) |
| `data/processed/` | Every table behind the results, plus `summary.json` |
| `outputs/` | Chart (PNG and PDF) and run log |

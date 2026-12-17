# Draft Pick Trade Value: Trade Down, Don't Trade Up

*Prepared as an analyst engagement for Fairfield Sports Group. The one-page decision memo is [`decision_memo.docx`](decision_memo.docx), addressed to the General Manager, Fairfield Aviators (November 2026).*

**Question:** an NFL team holds pick #15 and has two offers on the table.

- **Offer 1 (trade down):** give #15, get #26 plus the partner's 2027 second-round pick.
- **Offer 2 (trade up):** give #15, #79 and our 2027 fourth-round pick, get #9.

Which offer, if either, should the team take?

**Answer:** take Offer 1 and decline Offer 2. On 16 complete draft classes, trading down adds **+13.5** units of career value (Approximate Value, AV) over holding the pick, and trading up loses **26.0**. Both offers look fair on the traditional Jimmy Johnson trade chart. The historical record separates them sharply, because that chart is much steeper than what picks actually produce.

![Pick value curve](outputs/pick_value_curve.png)

## Results (25% discount rate on 2027 picks)

| Option | Value received | Value given | Surplus vs holding |
|---|---|---|---|
| Hold #15 | 44.25 | 44.25 | 0.00 |
| Offer 1: #26 + 2027 R2 | 37.13 + 25.74 / 1.25 = 57.72 | 44.25 | **+13.48** |
| Offer 2: #9 | 49.68 | 44.25 + 19.99 + 14.31 / 1.25 = 75.68 | **-26.00** |

| Pick | Curve AV | vs #15 | Jimmy Johnson points | JJ vs #15 |
|---|---|---|---|---|
| #9 | 49.68 | 1.12 | 1,350 | 1.29 |
| #15 | 44.25 | 1.00 | 1,050 | 1.00 |
| #26 | 37.13 | 0.84 | 700 | 0.67 |
| 2027 R2 (about #55) | 25.74 | 0.58 | 350 | 0.33 |
| #79 | 19.99 | 0.45 | 195 | 0.19 |
| 2027 R4 (about #115) | 14.31 | 0.32 | 64 | 0.06 |

**How far the result is from flipping:**

| What would have to be true for Offer 1 to lose to holding | Break-even |
|---|---|
| Discount rate on the 2027 R2 | 262% (the pick worth under 28% of an average #55) |
| Where the 2027 R2 lands, at 25% | later than about #173 |
| The player at #15 beats an average #15 by | 30.5%, the value of an average #3 overall pick |

- **Bootstrap** (2,000 resamples of the 16 classes, curve refit each time): Offer 1's surplus has a 90% interval of +12.2 to +14.9 and is positive in 100% of draws. Offer 2 runs from -27.9 to -24.1 and is positive in 0%. This is uncertainty in the curve, not in any one player. A single pick is very noisy (SD of about 27 AV for picks 13 to 32).
- **Offer 2 break-even:** the #9 player would need 75.7 AV, 52% above an average #9. That is more than the average top-12 quarterback (68.0).
- **The real risk is scouting:** the most sensitive assumption is the specific player available at #15 versus the one who will be there at #26. That is a scouting question, not a curve question.

## Method

- **Value measure:** Pro-Football-Reference weighted career Approximate Value (wAV). It weights peak seasons more, which fits a contending team.
- **Classes used:** 2000 to 2015 only (4,079 picks), so every career is complete. Using 2016 to 2020 classes would understate value at every slot. Picks after #256 are dropped.
- **Curve:** I fit five functional forms by weighted least squares to the mean AV at each pick. The stretched exponential, `V(p) = a * exp(-b * (p - 1)^c)` with a = 64.29, b = 0.06486, c = 0.6636, had the lowest AIC. It always declines and flattens after the top 10, like the raw data. An 11-pick moving average lands within 1.3 AV of the curve at every pick used.
- **Robustness:** the decision depends on ratios between picks, not levels. V(26) / V(15) is 0.84 to 0.85 under every variant I tried (all 21 classes, rescaled partial classes, winsorized AV, seasons started instead of AV, no functional form at all).
- **Discount rate:** 25% for 2027 picks. A 2027 pick helps in 2028 and later, mostly after a 2 to 3 year contention window. 25% sits between a neutral rate (about 10%) and the market habit of valuing a future pick one round lower (about 120% implied). Offer 1 still wins at the market rate.

## Limitations

- AV underrates offensive linemen and defensive backs and tracks team success. That bias is by position more than by pick slot, so it affects which player to take more than which offer to take.
- The curve ignores rookie contract cost, which rises with draft slot. Counting cost would favor trading down even more.
- Position cuts (`positional_cuts.csv`) have 16 to 47 players per cell. I use them for direction only.

## Data

**nflverse `draft_picks` release** (https://github.com/nflverse/nflverse-data), which mirrors Pro-Football-Reference draft and career data. Classes 2000 to 2020, 5,350 picks. The file is not stored here. `fetch_data.py` downloads it.

| Column | Meaning |
|---|---|
| `season`, `round`, `pick`, `team` | Draft slot |
| `player_name`, `position`, `college` | Player |
| `weighted_career_av` | Weighted career Approximate Value (blank means never played, set to 0) |
| `career_seasons_started`, `career_games`, `career_probowls`, `career_allpro_selections`, `last_season_played` | Career outcomes |
| `career_maturity` | `mature` for classes through 2015, `partial` after |

## Reproduce

```
pip install -r requirements.txt
python fetch_data.py      # downloads nflverse draft_picks, writes data/raw/historical_draft_outcomes.csv
python analysis.py        # about 30 seconds, 2,000 bootstrap refits, seed 9
python build_workbook.py  # optional: formula workbook
```

The published results were first run on an August 2026 copy of this data. nflverse updates career stats as players keep playing, so a fresh download moves a few values in the third decimal place. I reran on a December 2026 download: every number in this README is unchanged at the precision shown.

In `analysis_workbook.xlsx`, the yellow cells on `Summary` (discount rate, 2027 slots) drive live formulas. `Summary!B47` shows the gap between the workbook and `analysis.py`. It reads 0.0000 after recalculation.

## Files

| File | Contents |
|---|---|
| `decision_memo.docx` | One-page decision memo |
| `fetch_data.py` | Downloads and formats the draft data |
| `analysis.py` | Curve fit, valuations, discounting, break-evens, sensitivity, bootstrap, position cuts |
| `build_workbook.py`, `analysis_workbook.xlsx` | Formula workbook driven by the inputs on `Summary` |
| `data/processed/` | Every table behind the results, plus `summary.json` |
| `outputs/` | Curve chart and run log |

# Hitter Value Tiers: Pricing Bats on Measured Value

*Prepared as an analyst engagement for Fairfield Sports Group. The one-page decision memo is [`decision_memo.docx`](decision_memo.docx), addressed to the Lead Negotiator, Fairfield Sports Group (October 2026).*

**Question:** a front office is setting contract-extension tiers for three hitters with very different reputations: Luis Arraez (a .354 hitter), Kyle Schwarber (a .197 hitter with 47 home runs) and Jose Ramirez. Which tier does each one belong in, based on what they actually produced?

**Answer:** all three are Tier 2 (top-quartile regulars), at 41 to 46 runs above replacement. Batting average makes Arraez look like a different class of hitter than Schwarber. On measured run value, the gap between them is smaller than the noise in one season.

![Run value by event type](outputs/components_chart.png)

## Results

| Player | PA | Runs above replacement (season / per 600 PA) | Runs above average qualifier (season / per 600 PA) | Tier |
|---|---|---|---|---|
| Arraez | 617 | 46.2 / 44.9 | +17.9 / +17.4 | Tier 2 |
| Ramirez | 691 | 44.2 / 38.4 | +12.5 / +10.9 | Tier 2 |
| Schwarber | 720 | 41.2 / 34.4 | +8.2 / +6.9 | Tier 2 |

- The standard error is about 10 to 12 runs per 600 PA for each player, so the three are not statistically separable.
- Tiers hold in 17 of 18 sensitivity scenarios (two weight sets by three replacement levels). The one exception is Ramirez dropping to Tier 3 under FanGraphs weights with a 15-run replacement gap. Most of the difference between weight sets comes from how each one treats Ramirez's 22 intentional walks.

## Method

I built a linear-weights framework so every number traces back to event counts times a published run value.

- **Primary weights:** Tango, Lichtman and Dolphin, *The Book* (2007). Runs per event: 1B 0.47, 2B 0.77, 3B 1.04, HR 1.40, unintentional BB 0.31, HBP 0.34, IBB 0.18, SB 0.20, CS -0.38, out -0.26. An out is AB - H + SF + SH.
- **Sensitivity weights:** FanGraphs Guts 2023 (https://www.fangraphs.com/guts.aspx), wOBA weights divided by the 1.204 scale. IBB at zero, SB 0.200, CS -0.422.
- **Average baseline:** mean value per PA of the other 209 qualifiers (114,160 PA).
- **Replacement baseline:** league-average hitter minus 20 runs per 600 PA (FanGraphs, "Win Values Explained: Part Four"; Tom Tango's WAR wiki). The 400+ PA pool is stronger than the league (wOBA .333 vs .318), worth 7.5 runs per 600 PA, so replacement sits 27.5 runs per 600 PA below the average qualifier. I tested gaps of 15, 20 and 25 runs.
- **Tiers:** percentile bands of runs above replacement among the 209 comparison hitters. Tier 1 top 5%, Tier 2 75th to 95th percentile, Tier 3 middle half, Tier 4 bottom quartile.
- **Noise:** standard error per 600 PA from each player's own event rates (multinomial).

## Limitations

- Bat only. No defense, positional adjustment, park effects, platoon splits, or baserunning beyond SB and CS.
- One season of data.
- The 20-run replacement gap is a published convention, not something I derived.
- The comparison pool is 400+ PA hitters, which is a selected group. The 7.5-run adjustment accounts for that.

## Data

2023 MLB batting lines for every hitter with 400 or more plate appearances (212 players), from the **Lahman Baseball Database** (Sean Lahman / SABR, CC BY-SA 3.0), read through the `cdalzell/Lahman` package data. Stints with different teams are combined into one row. Primary position is the position with the most games, including DH.

The data file is not stored in this repo. `fetch_data.py` downloads the Lahman tables and builds it.

| Column | Meaning |
|---|---|
| `player_id`, `player_name`, `team`, `primary_pos`, `bats` | Identity (team is `A/B` for traded players) |
| `G`, `PA`, `AB`, `H` | Games, plate appearances, at bats, hits |
| `singles`, `doubles`, `triples`, `home_runs` | Hit types |
| `walks` (includes IBB), `intentional_walks`, `hit_by_pitch`, `sac_fly`, `sac_hit` | Other PA outcomes |
| `strikeouts`, `stolen_bases`, `caught_stealing`, `grounded_into_dp` | Other counts |
| `AVG`, `OBP`, `SLG` | Rate stats, recomputed from the counts |

## Reproduce

```
pip install -r requirements.txt
python fetch_data.py     # downloads Lahman tables, writes data/raw/batting_lines.csv
python framework.py      # writes outputs/
```

No randomness. I checked that the public Lahman data reproduces every output file in `outputs/` exactly. `framework.py` also asserts the data checks (PA and hit identities, rate stats match the counts, no duplicates).

## Files

| File | Contents |
|---|---|
| `decision_memo.docx` | One-page decision memo |
| `fetch_data.py` | Builds the input file from Lahman |
| `framework.py` | Weights, baselines, scoring, tiers, sensitivity |
| `outputs/player_values.csv` | The three players: value, standard error, tier, alternate-weights result |
| `outputs/components.csv` | Run value by event type vs the average qualifier |
| `outputs/sensitivity.csv` | Six scenarios per player |
| `outputs/all_players_scored.csv` | All 212 hitters scored under both weight sets |
| `outputs/components_chart.png` | The chart above |

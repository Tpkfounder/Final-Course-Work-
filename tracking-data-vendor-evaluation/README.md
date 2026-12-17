# Tracking Data Vendor Evaluation: What the Subscription Really Costs

*Prepared as an analyst engagement for Fairfield Sports Group. The one-page decision memo is [`decision_memo.docx`](decision_memo.docx), addressed to the Ownership, Fairfield Sports Group (December 2026).*

**Question:** a soccer club has a quote from a player-tracking data vendor: $240,000 a year. Should it sign, and what will it actually cost?

**Answer:** a **conditional buy**. Do not sign as offered. The real year-one cost is **$310k to $440k**, not $240k, once engineering, analyst time and tooling are counted. And the sample data had quality problems that a real pipeline would have to catch. I recommended signing only with:

1. a funded analyst or data engineer,
2. a paid pilot that passes data-quality checks, and
3. the vendor's event data replacing the current $80,000 event feed.

Otherwise, pass.

The vendor ("MeridianTrack"), its pricing and the sample data are **fictional**, built for a teaching scenario. The method is what carries over: test the data before you buy it, prove it answers a question you cannot answer today, and price the people, not just the license.

![Proof-of-concept passes](outputs/poc_passes_defenders_bypassed.png)

## 1. Proof of concept: a question event data cannot answer

Written before opening the data:

> For each of our completed passes, how many opposing outfield players did the pass take out of play, and how much space did the ball arrive into?

Event data has the ball's start and end points, so it can measure metres forward. It has no idea where the ten defenders were. "Defenders bypassed" needs every opponent's position when the pass is played and when it arrives. That is what tracking data adds.

| Pass | Metres forward | Defenders bypassed | Space at arrival (m) |
|---|---|---|---|
| E0001 | 7 | 0 | 8.5 |
| E0003 | 14 | 3 | 8.1 |
| E0005 | 5 | 4 | 5.3 |
| E0014 | 27 | 3 | 7.0 |
| E0016 | 27 | 3 | 5.9 |
| E0018 | 4 | 0 | 7.3 |

Pass E0005 goes only 5 metres forward but takes four defenders out of play. Event data would rank it near the bottom. The rank correlation between the two measures is 0.28. Six passes prove nothing statistically. The point is that the two measures disagree in ways that matter for evaluating midfielders.

**Robustness:** I reran the metric 9 ways (opponent positions averaged over 0, 2 or 5 frames, and a 0, 1 or 2 metre buffer to count as goal-side). E0014 and E0016 bypass 3 in every setting. E0005 bypasses 4 at the base setting, at least 2 with a buffer of 1 m or less, and 0 at 2 m, because the back four were only 0.5 to 1.6 m ahead of the ball.

## 2. Data quality: what a 40-second sample already showed

1. **Direction of play is wrong for one team in one possession.** Team B's goal kick starts at Team A's goal, and its shot ends at its own goal. Mirrored, everything lines up. I checked this three ways: goalkeeper positions, shot end points, and what happened next. The proof of concept only uses Team A's passes, whose direction checks out.
2. **Players teleport.** 86 single-frame moves exceed 3 m (over 30 m/s), up to 95.1 m in 0.1 s. The player on the ball is pinned to the ball during an event, then snaps back.
3. **Frame noise inflates speed.** The median raw speed is 9.8 m/s, which is sprint pace. A 0.5 s rolling mean brings it to 4.4 m/s. Any speed or distance metric needs smoothing first.

These are the checks a real pipeline has to automate, which is why my cost estimate goes above the vendor's setup hours.

## 3. Cost model

| Item | Low | High | Reasoning |
|---|---|---|---|
| Subscription | $240,000 | $240,000 | Vendor quote |
| Setup hours | 40 | 160 | Vendor says 40 to 80. High end doubles it for the QA problems above and XML schema mapping |
| Engineering rate | $75/hr | $125/hr | Internal time to contractor |
| Maintenance | 4 h/wk | 6 h/wk | 40 weeks in year one, 52 after |
| Analyst time | 0.5 FTE | 1.0 FTE | Vendor says a 4 to 6 month ramp |
| Analyst cost | $85,000 | $110,000 | Loaded, per FTE-year |
| Head of analytics oversight | 0.05 FTE | 0.10 FTE | At $140,000 loaded |
| Storage | 100 GB | 1,500 GB | Parquet only, up to keeping raw XML |
| Compute and tooling | $4,000 | $25,000 | Warehouse, notebooks, BI seats |
| Event-feed swap | -$80,000 | -$80,000 | Only if the vendor's events replace the current feed |

| | Low | High |
|---|---|---|
| **Year one total** | **$308,528** | **$439,414** |
| Steady-state annual | $309,128 | $428,414 |
| Internal cost on top of the subscription (year one) | $68,528 (29%) | $199,414 (83%) |
| Year one, net of the event-feed swap | $228,528 | $359,414 |

**Data volume:** 96 minutes per match x 60 s x 10 Hz x 23 tracked objects is 1.32 million rows per match, or about 2.0 billion rows for four seasons. That is about 40 GB as Parquet. Storage costs $28 to $414 a year. Storage is not where the money goes. People are.

**Left out (all push the cost up):** the cost of switching event vendors, player-consent handling, and what the analysts stop doing to work on this.

## Data

The tracking and event samples are synthetic files written for a teaching scenario. They are **not published here**. The schema is below so the code can be read and adapted to a real feed.

**Tracking sample** (8,888 rows: 404 frames at 10 Hz x 22 players): `match_id`, `possession_id`, `frame_id`, `timestamp_sec`, `team_id`, `player_id`, `player_role`, `shirt_number`, `x`, `y` (metres, pitch centred at 0,0, 105 x 68), `ball_x`, `ball_y`, `ball_possession_team`, `event_id`.

**Event sample:** `event_id`, `match_id`, `possession_id`, `timestamp_sec`, `frame_start`, `frame_end`, `event_type`, `team_id`, `player_id`, `outcome`, `receiver_player_id`, `start_x`, `start_y`, `end_x`, `end_y`, `duration_sec`.

Events join to tracking by frame window (`frame_start` to `frame_end`). Goalkeepers are excluded from the defenders count.

## Reproduce

Without the sample files, `analysis.py` cannot be rerun from this repo. Everything it produced is in `data/processed/` and `outputs/`. With files of the schema above placed at `data/raw/tracking_sample.xlsx` and `data/raw/event_sample.xlsx`:

```
pip install -r requirements.txt
python analysis.py         # a few seconds, no randomness
python build_workbook.py   # cost model workbook
```

The workbook (`analysis_workbook.xlsx`) runs from `data/processed/` and works without the raw files. Change any yellow cell on `Cost_Inputs` and every total updates. `Summary!D16` is the gap between the workbook's formulas and `analysis.py`, and it reads 0.0000.

## Files

| File | Contents |
|---|---|
| `decision_memo.docx` | One-page decision memo |
| `analysis.py` | Schema checks, data QA, proof-of-concept metric, robustness, chart, scale-up, cost model |
| `build_workbook.py`, `analysis_workbook.xlsx` | Cost and scale-up model as live formulas, pass table, QA findings |
| `data/processed/` | Pass metrics, robustness grid, QA findings, cost inputs, `summary.json` |
| `outputs/` | Pass chart and run log |

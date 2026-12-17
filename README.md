# Thomas Koetzner: Analytics Portfolio

Five decision analyses: pricing, capital allocation, risk and vendor evaluation. Each one starts from a decision someone has to make, puts a number on the options, shows how far that number can move, and ends with a recommendation. The settings are pro sports front offices. The methods are the ones any business uses for buy-or-pass, how-much-to-pay and how-much-risk questions.

| Project | Decision | Headline | Methods |
|---|---|---|---|
| [Fourth-down decision chart](fourth-down-decision-chart/) | Replace an NFL team's fourth-down chart? | The old chart costs about **0.66 wins a season** (range 0.4 to 0.75). Change it. | Win-probability model, expected-value grid, shrinkage for sparse data, bootstrap |
| [Draft pick trade value](draft-pick-trade-value/) | Trade up, trade down, or hold at pick #15? | Trading down adds **+13.5** career value; trading up loses **26.0**. | Curve fitting and model selection (AIC), discounting, break-even analysis, bootstrap |
| [Pitcher extension durability](pitcher-extension-durability/) | How many years to guarantee a 31-year-old starter? | 76% to 79% available next season, only **37% to 44%** three straight. Guarantee three, vest two. | Cohort base rates, Wilson intervals, sensitivity analysis, survivorship |
| [Tracking data vendor evaluation](tracking-data-vendor-evaluation/) | Sign a $240k-a-year data subscription? | Real year-one cost is **$310k to $440k**. Conditional buy. | Data QA, proof of concept, total cost of ownership model |
| [Hitter value tiers](hitter-value-tiers/) | Which contract tier for three hitters? | A .197 hitter and a .354 hitter are worth about the same. All three are Tier 2. | Linear weights, replacement level, sensitivity across weight sets |

## How each project is built

- **A decision first.** Every README opens with the question, the answer and the recommendation. Each project also includes the one-page decision memo I wrote for the client, Fairfield Sports Group.
- **Reproducible.** Each project has a `fetch_data.py` that downloads its public data and an analysis script that rebuilds every number. I reran each one from a clean download before publishing. Where the public data has been updated since the original run, the README says what changed.
- **Two ways to check.** Most projects include an Excel workbook that recomputes the key results with live formulas and a check cell that compares them against the Python output.
- **Honest ranges.** Results come with intervals, a sensitivity table and a break-even ("what would have to be true for this to flip"). Each README lists what the analysis leaves out.

## Running a project

Each folder is self-contained, with Python 3.11+:

```
cd fourth-down-decision-chart
pip install -r requirements.txt
python fetch_data.py
python analysis.py
```

See each folder's README for its own steps and run times.

## Data and licensing

No raw data is stored in this repo. Each project downloads its data from the original public source or describes it with a schema.

- **NFL play-by-play and draft data:** [nflverse](https://github.com/nflverse/nflverse-data) (draft outcomes mirror Pro-Football-Reference).
- **MLB data:** the [Lahman Baseball Database](https://sabr.org/lahman-database/) (Sean Lahman / SABR, CC BY-SA 3.0). Derived tables built from it are shared under the same license.
- **Tracking data:** the vendor evaluation uses fictional sample data that is not published. Its README gives the schema.

Code is released under the MIT License (see `LICENSE`).

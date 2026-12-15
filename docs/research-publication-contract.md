# GEO_TRADE Research Publication Contract

Status: proposed workflow contract  
Audience: quantitative research pipeline, Lovable, NR TECH research website

## Objective

Turn reproducible GEO_TRADE analyses into reviewable research articles. The publication layer must explain what was measured, how it was measured, which data were used, and what the analysis cannot establish.

## Research artifact lifecycle

1. **Dataset selection** — select symbol(s), timeframe(s), UTC interval, source, and data-quality status.
2. **Analysis execution** — run a versioned analysis with explicit parameters and deterministic inputs.
3. **Validation** — verify timestamp continuity, missing intervals, duplicates, invalid OHLC, sample size, and data freshness.
4. **Review** — inspect calculations, charts, assumptions, and limitations.
5. **Draft generation** — create Markdown with metadata, methodology, results, visualizations, and references to the underlying run.
6. **Editorial approval** — human approval is required before public publication.
7. **Publication** — publish to the research website through its supported CMS/API; retain the immutable analysis artifact and publication revision.

## Required article metadata

- Stable article ID and slug.
- Title, abstract, tags, and publication status.
- Creation and publication timestamps in UTC.
- Author/editor attribution.
- GEO_TRADE software version and source commit.
- Dataset ID or immutable dataset fingerprint.
- Market source, instrument(s), timeframe(s), and UTC observation interval.
- Analysis method, parameters, and calculation version.
- Data-quality summary and exclusions.
- Chart/image references with accessible text descriptions.

## Required article structure

1. Research question and scope.
2. Executive summary.
3. Data source and observation period.
4. Methodology and assumptions.
5. Results with units, sample sizes, and visualizations.
6. Robustness checks and sensitivity analysis where applicable.
7. Limitations, data-quality caveats, and potential biases.
8. Reproducibility information and references.

## Publication safeguards

- A draft must never be published automatically without an explicit editorial approval state.
- Never describe delayed or stale quotes as real-time.
- Never silently alter source timestamps or infer missing prices.
- Distinguish descriptive statistics, historical associations, backtest results, and out-of-sample evidence.
- Any strategy evaluation must account for spread, fees, slippage, market hours, survivorship, look-ahead bias, and temporal leakage where relevant.
- Do not claim predictive power or profitability without appropriately designed out-of-sample evidence.
- Research content is informational and is not individualized investment advice.
- Do not publish broker account identifiers, balances, credentials, terminal paths, or private user data.

## Initial output format

The first implementation should generate versioned Markdown and machine-readable JSON metadata. Website publishing integration comes later and must use a dedicated server-side credential or CMS token. No publishing secret may be embedded in Lovable frontend code.

## Editorial states

- `queued`: analysis artifact exists but has not been reviewed.
- `draft`: article draft generated.
- `in_review`: awaiting editorial review.
- `approved`: approved for publication.
- `published`: successfully published; retain destination URL and revision.
- `rejected`: rejected with an editorial reason.

## Delivery sequence

1. Define immutable analysis-run and dataset provenance records.
2. Generate Markdown and JSON artifacts from validated research outputs.
3. Add review/approval controls.
4. Integrate the website CMS/API server-side.
5. Add publication history, revisions, and failure recovery.

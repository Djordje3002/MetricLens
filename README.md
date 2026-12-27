[![MetricLens — Analytics RAG](docs/overview.svg)](index.html)

[![Regression checks](https://github.com/Djordje3002/MetricLens/actions/workflows/ci.yml/badge.svg)](https://github.com/Djordje3002/MetricLens/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-395578)
![Mode](https://img.shields.io/badge/Default-offline-147861)

# MetricLens

An analyst asks for February net sales by region. MetricLens retrieves the definition, generates a typed query plan and returns three amounts. Every amount carries the IDs of the orders behind it. A second implementation checks both membership and arithmetic before the answer is released.

**[Download the interactive demo](https://github.com/Djordje3002/MetricLens/raw/refs/heads/main/index.html)** · [Run locally](#run-locally) · [Evaluation](#evaluation) · [Model integration](#model-integration)

Open the downloaded HTML file and change the example question. Each replay includes the actual answer, evidence and internal trace captured from the Python pipeline. The file works offline. Start the local service to ask new questions.

## Run locally

Use Python 3.11 or newer. The default path needs no API key or model download.

```sh
git clone https://github.com/Djordje3002/MetricLens.git
cd MetricLens
python3 -m venv .venv
source .venv/bin/activate
python app.py ask "Net sales by region in February"
python app.py serve
```

Open [the local app](http://127.0.0.1:8313). In another terminal, the same pipeline accepts JSON.

```sh
curl -s http://127.0.0.1:8313/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Refund rate by month"}'
```

## Follow an answer to its inputs

For **“Net sales by region in February”** the returned plan selects `net_sales`, groups by `region` and filters `month` to `2026-02`. The compiler supplies the completed-order predicate.

| Region | Net amount | Source orders |
| --- | ---: | --- |
| North | 265.00 USD | B01, B03, B04 |
| South | 124.10 USD | B02, B05 |
| West | 382.00 USD | B06, B07, B08 |
| **Total** | **771.10 USD** | **8 completed orders** |

Order B09 was canceled. Including it would inflate the South result by 11.00 USD. Check the [order rows](data/orders.csv), the [definition cards](data/catalog.json), or open **Inspect full trace** to see the exact SQL and parameters.

```mermaid
flowchart TD
    A[Question] --> B[Retrieve metric cards]
    B --> C{Valid typed plan?}
    C -->|No| D[Ask for clarification]
    C -->|Yes| E[Parameterized SQLite]
    C -->|Yes| F[Python reference calculation]
    E --> G{Same IDs and fractions?}
    F --> G
    G -->|Yes| H[Evidence and answer]
    G -->|No| I[Stop before generation]
```

## Query contract

The catalog contains net sales, gross sales, refund rate, average order value, completed orders and distinct buyers. Use one metric and at most one grouping per question.

| Field | Supported values |
| --- | --- |
| Month | January, February, March 2026 or YYYY-MM within that range |
| Region | North, South, West |
| Channel | Web, App |
| Group | Month, region, channel or a single total |

```sh
python app.py ask "Refund rate by month"
python app.py ask "Average order value by channel in March"
python app.py ask "Unique buyers in North"
python app.py ask "How much revenue did we make?"
```

The final question should prompt clarification. Gross and net revenue differ. A missing population produces an abstention, while a zero denominator produces an explicit undefined rate.

## Engineering decisions

- [Retrieval and planning](planner.py) rank metric cards using phrase matches, alias overlap and definition terms. Exact aliases take a deterministic path. Ambiguous or unsupported scopes stop before SQL. An optional planner can select a retrieved metric for unresolved language.
- [The compiler](warehouse.py) maps allowlisted metric and dimension IDs to expressions. Values are bound separately and SQLite is placed in query-only mode after ingestion. The model has no SQL execution tool.
- The verifier filters the original CSV records in Python and compares **source IDs, numerator and denominator** for every bucket. A mismatch raises an error before generation. Group-level ratios use sums of cents and round once at display time.
- [The response layer](app.py) keeps the definition, plan, compiled query, parameters, order IDs and verified result together. Distinct buyers are counted at the requested grain. Summing the three monthly counts would yield 22, while only 12 buyers appear across the quarter.

## Evaluation

| Check | Result on the bundled synthetic data |
| --- | ---: |
| [Question-level expectations](cases.json) | 25 / 25 |
| Executions checked against the Python implementation | 17 |
| Questions routed to clarification | 8 |
| [Plan combinations checked](test_pipeline.py) | 1,152 / 1,152 |

The plan test enumerates 6 metrics × 4 groupings × 4 month settings × 4 region settings × 3 channel settings. A separate test injects a disagreement to verify that the answer is blocked.

These checks cover a closed grammar and a 27-row fixture. Both paths share the parsed intent and input rows. Agreement cannot validate the business definition or detect a misinterpreted question. Optional model summaries are outside the numerical test result.

## Bring another order file

```sh
python app.py serve --orders private/orders.csv
```

Use the same headers, periods and enumerated dimensions as [the fixture](data/orders.csv). Amounts are integer cents and order IDs must be unique. To expand the schema, update the catalog, scope validator, compiler and reference implementation together. Both implementations materialize the dataset, which makes this design suitable for reviewable extracts.

## Model integration

**[CPU model experiment](https://github.com/Djordje3002/FolioRAG/blob/main/docs/inference.md)** · The Qwen 2.5 1.5B example passed the source checks. The report compares the first and revised output contracts and shows the questions, source answers and any accepted summaries.

The default answer uses a verified calculation and its metric definition. For generative RAG, start a local OpenAI-compatible server with JSON Schema output support and substitute its loaded model ID below.

```sh
export RAG_URL=http://127.0.0.1:1234/v1
python app.py serve --model YOUR_CHAT_MODEL
python app.py serve --planner YOUR_CHAT_MODEL --model YOUR_CHAT_MODEL
```

The second command is an alternative with a model planner for unresolved metric names. A plan must use one of the retrieved cards and preserve the parsed scope. Failed planning returns a clarification.

[The model adapter](model.py) accepts loopback HTTP only. It builds a JSON Schema for `/chat/completions` from required source IDs. The model writes a sentence per ID. The application attaches the original source text and validates coverage, vocabulary and numeric tokens. Every returned bucket must keep its label, value and unit. Valid output appears in `model_summary` alongside the baseline. If synthesis fails, the response keeps the baseline and reports `offline fallback`. A matching quote alone cannot prove entailment. Check the evidence before trusting a generated interpretation.

## Reproduce the checks

```sh
python -m unittest discover -v
python app.py evaluate
python preview.py --check
```

[GitHub Actions](.github/workflows/ci.yml) runs the Python checks on 3.11 and 3.13. [Browser checks](browser_check.py) use Chrome and Playwright on 3.11 to run every example offline at phone width and against the local service at desktop width. [Model tests](test_model.py) use a loopback HTTP fixture. They validate the protocol and rejection behavior without measuring a particular model's quality.

After editing the bundled synthetic examples, run `python preview.py --record` and review the HTML diff before committing. Recorded examples become public when committed. Keep private inputs outside the repository's tracked files.

## Scope

This is a local engineering demonstration. The HTTP service binds to loopback and has no user authentication, rate limiting or deployment infrastructure. The downloadable replay contains synthetic data only.

**Explore the other projects** · [FolioRAG](https://github.com/Djordje3002/FolioRAG) · [FaultlineGraph](https://github.com/Djordje3002/FaultlineGraph)

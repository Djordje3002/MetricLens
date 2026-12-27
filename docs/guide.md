# MetricLens guide

[Back to the project](../README.md) · [HTTP API](#http-api) · [Local model](#local-model) · [Checks](#checks)

Run these commands from the repository root after completing the [quick start](../README.md#run-locally). Use one server at a time on the default port.

## Supported questions

The local service accepts one metric, up to one grouping and optional filters. The bundled dataset covers the first quarter of 2026.

| Field | Accepted values |
| --- | --- |
| Metric | Net sales, gross sales, refund rate, average order value, completed orders or unique buyers |
| Group | Month, region, channel or a single total |
| Month | January through March 2026, also written as `2026-01` through `2026-03` |
| Region | North, South or West |
| Channel | Web or App |

Use `by month` to compare months. The default parser rejects multiple explicit months in a single filter. An ambiguous term such as “revenue” requires a more specific metric.

```sh
python3 app.py ask "Average order value by channel in March"
python3 app.py ask "Refund rate by month"
python3 app.py ask "Unique buyers in North"
```

## Inspect a response

| Field | What to check |
| --- | --- |
| `status` | `answered` includes a result, `clarify` asks for a clearer plan and `abstained` means no completed orders matched. |
| `trace.retrieved` | Up to three catalog matches with alias and overlap scores. |
| `trace.plan` | Metric, grouping and filters used by both implementations. |
| `trace.sql` and `trace.parameters` | SQL template and bound values. |
| `trace.rows` | Each bucket’s displayed value, exact numerator, denominator and contributing order IDs. |
| `trace.verified` | True when the SQL and Python implementations agree on every bucket, fraction and order ID. |

A zero denominator returns `undefined` for that bucket. A verification mismatch stops execution before generation. Monetary values stay in integer cents until the display step, which rounds half up.

## Use another order file

Start with [the sample CSV](../data/orders.csv) and preserve the headers. Provide a unique alphanumeric order ID and a nonempty buyer ID. Each row must use the supported month, region and channel values, plus a status of `paid` or `canceled`. Refunds must be between zero and the gross amount.

```sh
python3 app.py serve --orders private/orders.csv
```

The application loads the CSV into memory and creates a fresh in-memory SQLite database for each execution. The SQL connection switches to query-only mode after insertion. This design suits small extracts that fit in memory.

To add a metric, update its [catalog card](../data/catalog.json), expression in `FORMULAS` and independent implementation in `oracle` in [warehouse.py](../warehouse.py). Add examples to [cases.json](../cases.json) and update the [plan enumeration test](../test_pipeline.py).

## HTTP API

Start `python3 app.py serve`. In a second terminal, request the built-in examples or submit a question of up to 480 characters.

```sh
curl -s http://127.0.0.1:8313/examples
curl -s http://127.0.0.1:8313/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Net sales by region in February"}'
```

The [HTTP service](../runtime.py) returns the answer, evidence, trace, generation mode and elapsed time. It binds to loopback and defaults to port 8313. Set `--port` to choose another port. The demo has no user authentication or rate limiting. Keep it local.

## Local model

The default pipeline runs without a model. For a generated summary, start an OpenAI-compatible server on loopback with JSON Schema support. The [recorded CPU run](https://github.com/Djordje3002/FolioRAG/blob/main/docs/inference.md) used Ollama with Qwen 2.5 1.5B. With that model already installed and the server listening on port 11434, run the following command.

```sh
RAG_URL=http://127.0.0.1:11434/v1 python3 app.py serve --model qwen2.5:1.5b
```

The chat model must cover every result bucket and preserve the values and units. To also try model-assisted metric selection, add `--planner qwen2.5:1.5b` to the command. The planner can choose from retrieved cards when the alias is unresolved. It cannot change the parsed scope or supply SQL. A rejected plan returns a clarification.

[The adapter](../model.py) checks required source IDs, word overlap and numeric tokens. On success, `model_summary` appears alongside the original answer. On a failed generation check the original answer remains available and `generation` reads `offline fallback`. These checks cannot establish the meaning of every sentence. Compare the interpretation with its evidence.

## Checks

```sh
python3 -m unittest discover -v
python3 app.py evaluate
python3 preview.py --check
```

- [Pipeline tests](../test_pipeline.py) cover plan validation, group membership, exact arithmetic and verification failures.
- [Model tests](../test_model.py) exercise the HTTP contract with a local fixture. The separate [CPU report](https://github.com/Djordje3002/FolioRAG/blob/main/docs/inference.md) records real model output on the synthetic examples.
- [GitHub Actions](../.github/workflows/ci.yml) runs Python 3.11 and 3.13. The 3.11 job also runs [Chrome checks](../browser_check.py) on the offline file at phone width and the live server at desktop width.

After changing the bundled examples, use `python3 preview.py --record` to regenerate the offline demo. Review the HTML diff before committing because recorded examples are public. Keep private data outside the tracked files.

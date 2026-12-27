# MetricLens

Ask a sales question in plain English and follow the answer back to individual orders. MetricLens retrieves a metric definition, compiles a SQL query and checks the result with a separate Python calculation.

**[Download the offline demo](https://github.com/Djordje3002/MetricLens/raw/refs/heads/main/index.html)** &nbsp; · &nbsp; [Run locally](#run-locally) &nbsp; · &nbsp; [Evaluation](#evaluation) &nbsp; · &nbsp; [API and models](docs/guide.md)

[![MetricLens verifies February net sales for three regions across eight orders](docs/overview.svg)](https://github.com/Djordje3002/MetricLens/raw/refs/heads/main/index.html)

[![Regression checks](https://github.com/Djordje3002/MetricLens/actions/workflows/ci.yml/badge.svg)](https://github.com/Djordje3002/MetricLens/actions/workflows/ci.yml) &nbsp; Python 3.11+ &nbsp; · &nbsp; SQLite · Python standard library &nbsp; · &nbsp; No API key required

## Where did the $124.10 come from?

> **Net sales by region in February**

The [catalog](data/catalog.json) defines net sales as completed order value less refunds, attributed to the original order month. The February query returns three groups.

| Region | Net sales | Contributing orders |
| --- | ---: | --- |
| North | $265.00 | B01, B03, B04 |
| South | **$124.10** | [B02](data/orders.csv#L12), [B05](data/orders.csv#L15) |
| West | $382.00 | B06, B07, B08 |

For South, B02 contributed 89.10 USD after a 9.90 USD refund. B05 contributed 35.00 USD after a 5.00 USD refund. [B09](data/orders.csv#L19) was canceled. Including it would overstate sales by 11.00 USD.

Open the downloaded HTML and expand **Inspect full trace**. The first example shows the definition, SQL, parameters and order IDs. The other five recorded examples include an ambiguous request and a zero denominator.

## Run locally

```sh
git clone https://github.com/Djordje3002/MetricLens.git
cd MetricLens
python3 app.py ask "Net sales by region in February"
python3 app.py serve
```

Open [MetricLens on port 8313](http://127.0.0.1:8313) and try a question that changes the calculation.

| Ask | Expected behavior |
| --- | --- |
| `How much revenue did we make?` | Ask whether the user means gross or net sales. |
| `Unique buyers by month` | Return 6, 8 and 8 buyers. |
| `Unique buyers` | Return 12 across the quarter. Repeat buyers count once. |
| `Refund rate in West in January` | Report an undefined rate because gross sales were zero. |
| `How many orders in West in January on App?` | Report that no completed orders match. |

## How a question becomes a verified result

```mermaid
flowchart TD
    A[Question] --> B[Retrieve metric definitions]
    B --> C{Valid plan?}
    C -->|No| D[Ask for clarification]
    C -->|Yes| E[Parameterized SQL]
    C -->|Yes| F[Independent Python calculation]
    E --> G{Same order IDs and exact fractions?}
    F --> G
    G -->|Yes| H[Answer with evidence]
    G -->|No| I[Block the answer]
```

[The planner](planner.py) retrieves metric definitions and resolves one metric, one grouping and optional filters. [The compiler](warehouse.py) maps those choices to known SQL expressions and binds the filter values separately. An optional model can help select the metric. It never supplies executable SQL.

<details>
<summary><strong>Inspect the SQL for February sales</strong></summary>

```sql
SELECT region AS bucket, SUM(gross_cents - refund_cents) AS n, 100 AS d,
       GROUP_CONCAT(id) AS lineage FROM orders
WHERE status = ? AND month = ?
GROUP BY 1 ORDER BY 1
```

The bound values are `paid` and `2026-02`. For South the query returns 12,410 cents and a denominator of 100. The Python calculation must match both numbers and the two order IDs before formatting the result in dollars.

</details>

## Evaluation

| Check | Result on the bundled synthetic orders |
| --- | ---: |
| [Questions with expected outputs](cases.json) | 25 / 25 matched |
| Plans executed and checked independently | 17 |
| Requests sent back for clarification | 8 |
| [Supported plan combinations](test_pipeline.py) | 1,152 / 1,152 agreed |

The 1,152 combinations cover six metrics, four grouping choices and every supported month, region and channel filter, including omitted filters. A separate test deliberately introduces a disagreement and checks that the system blocks the answer.

**What verification covers.** SQL and Python can agree on the arithmetic and still answer a misinterpreted question. Both use the same plan and the same [27 input rows](data/orders.csv). That is why the interface exposes the definition and filters alongside each number.

Run `python3 app.py evaluate` to reproduce the 25 question outcomes. See [the guide](docs/guide.md) for the query language, custom orders and local models, or [inspect a recorded model response](https://github.com/Djordje3002/FolioRAG/blob/main/docs/inference.md#metriclens).

---

**Related projects** &nbsp; [FolioRAG](https://github.com/Djordje3002/FolioRAG) for document retrieval · [FaultlineGraph](https://github.com/Djordje3002/FaultlineGraph) for incident analysis

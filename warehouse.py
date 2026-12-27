"""A read-only SQL execution path with a second implementation of each metric."""
import csv
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import sqlite3
from contextlib import closing

from planner import Plan, MONTHS, REGIONS, CHANNELS

# SQL returns rational components. No grouping of rounded per-row values.
FORMULAS = {
    "net_sales": ("SUM(gross_cents - refund_cents)", "100"),
    "gross_sales": ("SUM(gross_cents)", "100"),
    "refund_rate": ("100 * SUM(refund_cents)", "SUM(gross_cents)"),
    "aov": ("SUM(gross_cents - refund_cents)", "100 * COUNT(*)"),
    "orders": ("COUNT(*)", "1"),
    "buyers": ("COUNT(DISTINCT buyer)", "1"),
}
DIMENSIONS = {"total": "'All'", "month": "month", "region": "region", "channel": "channel"}


def compile_query(plan: Plan):
    numerator, denominator = FORMULAS[plan.metric]
    dimension = DIMENSIONS[plan.group]
    clauses, params = ["status = ?"], ["paid"]
    for field in ("month", "region", "channel"):
        value = getattr(plan, field)
        if value is not None:
            clauses.append(field + " = ?")
            params.append(value)
    sql = (f"SELECT {dimension} AS bucket, {numerator} AS n, {denominator} AS d,\n"
           "       GROUP_CONCAT(id) AS lineage FROM orders\n"
           "WHERE " + " AND ".join(clauses) + "\nGROUP BY 1 ORDER BY 1")
    return sql, params


def read_orders(path: Path):
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    seen = set()
    for row in rows:
        if (not row["id"].isalnum() or row["id"] in seen or not row["buyer"]
                or row["region"] not in REGIONS or row["month"] not in MONTHS.values()
                or row["channel"] not in CHANNELS or row["status"] not in ("paid", "canceled")):
            raise ValueError("Invalid or duplicate order")
        seen.add(row["id"])
        for key in ("gross_cents", "refund_cents"):
            row[key] = int(row[key])
        if not 0 <= row["refund_cents"] <= row["gross_cents"] <= 10**10:
            raise ValueError("Invalid order amounts")
    return rows


def oracle(rows, plan):
    """Rebuild group membership and exact fractions without SQL."""
    groups = {}
    for row in rows:
        if row["status"] != "paid":
            continue
        if plan.month and row["month"] != plan.month:
            continue
        if plan.region and row["region"] != plan.region:
            continue
        if plan.channel and row["channel"] != plan.channel:
            continue
        groups.setdefault(row.get(plan.group, "All"), []).append(row)
    result = {}
    for bucket, items in groups.items():
        gross = sum(item["gross_cents"] for item in items)
        refunds = sum(item["refund_cents"] for item in items)
        values = {
            "gross_sales": (gross, 100), "net_sales": (gross - refunds, 100),
            "refund_rate": (refunds * 100, gross), "aov": (gross - refunds, len(items) * 100),
            "buyers": (len({item["buyer"] for item in items}), 1), "orders": (len(items), 1)
        }
        result[bucket] = (*values[plan.metric], sorted(item["id"] for item in items))
    return result


def display(numerator, denominator, unit):
    if denominator == 0:
        return "undefined"
    if unit == "count":
        return str(numerator)
    number = (Decimal(numerator) / denominator).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{number}%" if unit == "%" else f"{number} USD"


def execute(rows, plan, unit):
    sql, params = compile_query(plan)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("""CREATE TABLE orders (
            id TEXT PRIMARY KEY, month TEXT, region TEXT, channel TEXT,
            buyer TEXT, gross_cents INTEGER, refund_cents INTEGER, status TEXT)""")
        db.executemany("INSERT INTO orders VALUES (:id,:month,:region,:channel,:buyer,"
                       ":gross_cents,:refund_cents,:status)", rows)
        db.commit()
        db.execute("PRAGMA query_only = ON")
        actual = {k: (n, d, sorted(ids.split(","))) for k, n, d, ids in db.execute(sql, params)}
    if actual != oracle(rows, plan):
        raise ArithmeticError("Independent membership or arithmetic check failed")
    values = [{"bucket": key, "value": display(n, d, unit), "numerator": n,
               "denominator": d, "orders": ids} for key, (n, d, ids) in actual.items()]
    return {"sql": sql, "parameters": params, "rows": values, "verified": True}

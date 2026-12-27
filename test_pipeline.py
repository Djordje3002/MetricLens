import itertools
import unittest
from unittest.mock import patch

from app import Analyst, evaluate
from planner import Plan, MONTHS, REGIONS, CHANNELS, GROUPS, validate, Clarify
from warehouse import compile_query, execute, display


class AnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyst = Analyst()

    def test_all_supported_plans(self):
        count = 0
        for args in itertools.product(self.analyst.cards, GROUPS, [None, *MONTHS.values()],
                                      [None, *REGIONS], [None, *CHANNELS]):
            plan = Plan(*args)
            result = execute(self.analyst.rows, plan, self.analyst.cards[plan.metric]["unit"])
            self.assertTrue(result["verified"])
            count += 1
        self.assertEqual(count, 1152)

    def test_rounding_and_zero(self):
        self.assertEqual(display(2355, 1000, "USD"), "2.36 USD")
        self.assertEqual(display(0, 0, "%"), "undefined")

    def test_distinct_counts_do_not_sum(self):
        grouped = self.analyst.ask("Unique buyers by month")["trace"]["rows"]
        total = self.analyst.ask("Unique buyers")["trace"]["rows"]
        self.assertGreater(sum(int(r["value"]) for r in grouped), int(total[0]["value"]))

    def test_no_dynamic_identifiers(self):
        plan = Plan("gross_sales", "region", "2026-01", "North", None)
        sql, params = compile_query(plan)
        self.assertIn("North", params)
        self.assertNotIn("North", sql)
        with self.assertRaises(KeyError):
            compile_query(Plan("unregistered", "total", None, None, None))

    def test_plan_integrity(self):
        filters = dict(group="month", month=None, region=None, channel=None)
        raw = dict(metric="net_sales", **filters)
        for change in [dict(metric="orders"), dict(group="region"), dict(sql="anything"),
                       dict(channel=["App"]), dict(region="West")]:
            with self.assertRaises(Clarify):
                validate(raw | change, ["net_sales"], filters)

    def test_planner_contract(self):
        analyst = Analyst(planner="fixture")
        intent = dict(metric="refund_rate", group="month", month=None, region=None, channel=None)
        with patch("planner.complete", return_value=intent):
            self.assertEqual(analyst.ask("Refunded dollars as a percentage by month")["trace"]["route"], "model")
        with patch("planner.complete", return_value={"sql": ""}):
            self.assertEqual(analyst.ask("Refunded dollars as a percentage by month")["status"], "clarify")

    def test_verification_blocks_bad_result(self):
        with patch("warehouse.oracle", return_value={}):
            with self.assertRaises(ArithmeticError):
                self.analyst.ask("Net sales")

    def test_end_to_end(self):
        report = evaluate()
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["verified_executions"], 17)

"""Run with: python3 -m unittest discover -s example

The expected totals are worked out in plain Python, straight from the CSVs.
If a join in the SQL counted a row twice, the two would no longer agree.
"""
import csv
import shutil
import statistics
import tempfile
import unittest
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import make_data
import run


def read(table):
    with open(make_data.DATA / f"{table}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def days_between(start, end):
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() / 86400


class ExampleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.csv = {table: read(table) for table in run.TABLES}
        cls.names = {c["campaign_id"]: c["campaign_name"] for c in cls.csv["campaigns"]}
        cls.answers = {credit: cls.ask(credit) for credit in ("last", "first")}

    @staticmethod
    def ask(credit):
        db, answers = run.load(make_data.DATA, credit), {}
        for path in (run.HERE / "queries").glob("*.sql"):
            _, columns, rows = run.run_query(db, path)
            answers[path.stem[:2]] = [dict(zip(columns, row)) for row in rows]
        db.close()
        return answers

    def test_generator_is_repeatable(self):
        with tempfile.TemporaryDirectory() as folder:
            make_data.main(folder)
            for table in run.TABLES:
                new = (Path(folder) / f"{table}.csv").read_text(encoding="utf-8")
                old = (make_data.DATA / f"{table}.csv").read_text(encoding="utf-8")
                self.assertTrue(new == old, f"{table}.csv changed")

    def test_costs_and_revenue_per_campaign(self):
        spend = defaultdict(float)
        for row in self.csv["ad_spend"]:
            spend[self.names[row["campaign_id"]]] += float(row["cost"])
        for credit, answers in self.answers.items():
            owner = {lead["lead_id"]: self.names.get(lead[f"{credit}_campaign_id"], "(no campaign)")
                     for lead in self.csv["leads"]}
            costs = {r["campaign"]: r for r in answers["01"]}
            money = {r["campaign"]: r for r in answers["02"]}
            self.assertEqual(set(costs), set(self.names.values()) | {"(no campaign)"})
            self.assertEqual(set(money), set(costs))
            for name in costs:
                with self.subTest(credit=credit, campaign=name):
                    leads = [l for l in self.csv["leads"] if owner[l["lead_id"]] == name]
                    deals = [d for d in self.csv["deals"] if owner[d["lead_id"]] == name]
                    won = [d for d in deals if d["status"] == "won"]
                    opened = [d for d in deals if d["status"] == "open"]
                    qualified = sum(l["qualified_at"] != "" for l in leads)
                    revenue = sum(float(d["value"]) for d in won)
                    self.assertEqual((costs[name]["leads"], costs[name]["qualified"], costs[name]["won"]),
                                     (len(leads), qualified, len(won)))
                    self.assertAlmostEqual(money[name]["won_revenue"], revenue, places=2)
                    self.assertEqual((money[name]["open_deals"], money[name]["lost_deals"]),
                                     (len(opened), len(deals) - len(won) - len(opened)))
                    self.assertAlmostEqual(money[name]["open_value"], sum(float(d["value"]) for d in opened), places=2)
                    if name in spend:
                        total = spend[name]
                        self.assertAlmostEqual(costs[name]["spend"], total, places=2)
                        self.assertAlmostEqual(costs[name]["cost_per_lead"], total / len(leads), delta=.006)
                        self.assertAlmostEqual(costs[name]["cost_per_qualified"], total / qualified, delta=.006)
                        self.assertAlmostEqual(costs[name]["cost_per_won"], total / len(won), delta=.006)
                        self.assertAlmostEqual(money[name]["revenue_per_dollar"], revenue / total, delta=.006)
                    else:
                        self.assertIsNone(costs[name]["cost_per_lead"])

    def test_some_leads_have_two_won_deals(self):
        won = [d["lead_id"] for d in self.csv["deals"] if d["status"] == "won"]
        self.assertGreater(len(won), len(set(won)), "the double-count trap is missing from the demo data")

    def test_changing_the_credit_rule_moves_revenue_but_never_the_total(self):
        totals = [round(sum(r["won_revenue"] for r in a["02"]), 2) for a in self.answers.values()]
        self.assertEqual(totals[0], totals[1])
        self.assertNotEqual(self.answers["first"]["02"], self.answers["last"]["02"])

    def test_sales_cycle(self):
        leads = {l["lead_id"]: l for l in self.csv["leads"]}
        days = defaultdict(list)
        for d in self.csv["deals"]:
            lead = leads[d["lead_id"]]
            if d["status"] == "won" and lead["clicked_at"]:
                days[self.names[lead["last_campaign_id"]]].append(days_between(lead["clicked_at"], d["closed_at"]))
        rows = {r["campaign"]: r for r in self.answers["last"]["03"]}
        self.assertEqual(set(rows), set(days))
        for name, values in days.items():
            self.assertEqual(rows[name]["won"], len(values))
            self.assertAlmostEqual(rows[name]["median_days"], statistics.median(values), delta=.051)
            self.assertAlmostEqual(rows[name]["slowest_days"], max(values), delta=.051)
            self.assertEqual(rows[name]["won_after_90d"], sum(v > 90 for v in values))

    def test_months_add_up_to_the_campaign_totals(self):
        months = self.answers["last"]["04"]
        paid = [r for r in self.answers["last"]["01"] if r["spend"]]
        for column in ("leads", "won"):
            self.assertEqual(sum(m[column] for m in months), sum(r[column] for r in paid))
        self.assertAlmostEqual(sum(m["spend"] for m in months), sum(r["spend"] for r in paid), places=1)
        self.assertGreater(months[-1]["open_pct"], 90)

    def test_tracking_health(self):
        for row in self.answers["last"]["05"]:
            leads = [l for l in self.csv["leads"] if self.names.get(l["last_campaign_id"]) == row["campaign"]]
            with_id = sum(any(l[c] for c in ("gclid", "gbraid", "wbraid", "fbclid", "meta_lead_id")) for l in leads)
            consent = sum(l["ad_consent"] == "granted" for l in leads)
            self.assertEqual((row["leads"], row["with_click_id"], row["consent_given"]), (len(leads), with_id, consent))

    def test_contact_details_are_made_up(self):
        for lead in self.csv["leads"]:
            self.assertRegex(lead["email"], r"^Lead\d{4}@example\.com$")
            self.assertRegex(lead["phone"], r"^(\(\d{3}\) 555-01\d\d)?$")

    def check_load_error(self, table, old, new, message):
        """Copy the data, replace text in one file, and expect a clear error."""
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(make_data.DATA, folder, dirs_exist_ok=True)
            path = Path(folder) / f"{table}.csv"
            text = path.read_text(encoding="utf-8")
            self.assertIn(old, text)
            path.write_text(text.replace(old, new, 1), encoding="utf-8")
            with self.assertRaisesRegex(run.DataError, message):
                run.load(folder)

    def test_bad_files_give_clear_errors(self):
        self.check_load_error("leads", "gbraid", "other", r"leads\.csv is missing column\(s\): gbraid")
        self.check_load_error("ad_spend", "2026-01-01", "1/1/2026", r"ad_spend\.csv line 2")
        self.check_load_error("deals", "USD", "EUR", "mixes currencies")
        self.check_load_error("deals", "DEMO-L", "NOPE-L", "points to an ID")
        self.check_load_error("ad_spend", ",C1,", ",C9,", "points to an ID")

    def changed(self, table, edit):
        """Load a copy of the data after edit(rows) has changed one table."""
        rows = read(table)
        edit(rows)
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(make_data.DATA, folder, dirs_exist_ok=True)
            with open(Path(folder) / f"{table}.csv", "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            db = run.load(folder)
        self.addCleanup(db.close)
        return db

    def test_a_lead_may_have_only_one_of_the_two_campaigns(self):
        def edit(rows):
            lead = next(r for r in rows if r["last_campaign_id"])
            lead["last_campaign_id"] = ""
        db = self.changed("leads", edit)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM leads").fetchone()[0], len(self.csv["leads"]))

    def test_an_unknown_campaign_is_counted_and_reported_but_does_not_stop_the_report(self):
        def edit(rows):
            for lead in [r for r in rows if r["last_campaign_id"] == "C1"][:2]:
                lead["last_campaign_id"] = "typo\x1b[31m"
        db = self.changed("leads", edit)
        _, columns, rows = run.run_query(db, run.HERE / "queries" / "01_cost_per_won_deal.sql")
        leads = {row["campaign"]: row["leads"] for row in rows}
        before = {r["campaign"]: r["leads"] for r in self.answers["last"]["01"]}
        self.assertEqual(leads["Inventory Software Search"], before["Inventory Software Search"] - 2)
        self.assertEqual(leads["(no campaign)"], before["(no campaign)"] + 2)
        note = run.unknown_campaigns(db, "last")
        self.assertIn("2 leads", note)
        self.assertNotIn("\x1b", note)  # the value comes from a web address, so it must not control the terminal
        self.assertIsNone(run.unknown_campaigns(db, "first"))

    def test_only_the_click_id_of_the_right_platform_counts(self):
        def edit(rows):
            lead = next(r for r in rows if r["last_campaign_id"] == "C1" and r["gclid"])
            lead["gclid"], lead["fbclid"] = "", "from-an-ordinary-post"
        _, columns, rows = run.run_query(self.changed("leads", edit), run.HERE / "queries" / "05_tracking_health.sql")
        after = {row["campaign"]: row["with_click_id"] for row in rows}
        before = {r["campaign"]: r["with_click_id"] for r in self.answers["last"]["05"]}
        self.assertEqual(after["Inventory Software Search"], before["Inventory Software Search"] - 1)

    def test_leads_from_a_month_without_spend_are_kept(self):
        def edit(rows):
            rows[:] = [r for r in rows if not r["day"].startswith("2026-11")]
        _, columns, rows = run.run_query(self.changed("ad_spend", edit), run.HERE / "queries" / "04_by_lead_month.sql")
        rows = [dict(zip(columns, row)) for row in rows]
        before = self.answers["last"]["04"]
        self.assertEqual([r["leads"] for r in rows], [r["leads"] for r in before])
        self.assertEqual((rows[-1]["lead_month"], rows[-1]["spend"], rows[-1]["revenue_per_dollar"]), ("2026-11", 0, None))

    def test_an_impossible_date_is_blamed_on_the_right_file(self):
        first = self.csv["leads"][0]["submitted_at"]
        self.check_load_error("leads", first, "2026-02-30T10:00:00-05:00", r"leads\.csv line 2: submitted_at")

    def test_a_time_without_a_time_zone_is_refused(self):
        first = self.csv["leads"][0]["submitted_at"]
        self.check_load_error("leads", first, first[:-6], r"leads\.csv line 2")


if __name__ == "__main__":
    unittest.main()

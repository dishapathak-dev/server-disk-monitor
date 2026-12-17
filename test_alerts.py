
import unittest
import tempfile
import csv
import os
from datetime import date

from alert import (
    read_disk_data,
    check_utilization,
    check_daily_growth,
    check_days_to_full,
    check_inode_divergence,
    evaluate_rules
)


def make_record(day, used, total=1000, inode=60):
    return {
        "date": date.fromisoformat(day),
        "used": used,
        "total": total,
        "inode": inode
    }


class TestDiskMonitor(unittest.TestCase):

    # TEST 1: Utilization threshold and hysteresis
    def test_utilization_hysteresis(self):
        records = [
    make_record("2026-09-01", 850),
    make_record("2026-09-02", 900),
    make_record("2026-09-03", 810),
    make_record("2026-09-04", 860)
]

        rule = {
            "id": "1",
            "host": "db-prod-01",
            "threshold_pct": 85,
            "hysteresis_pct": 3
        }

        alerts = check_utilization(records, rule)

        self.assertEqual(len(alerts), 2)
        self.assertIn("2026-09-01", alerts[0])
        self.assertIn("2026-09-04", alerts[1])

    # TEST 2: Daily growth for consecutive days
    def test_daily_growth_streak(self):
        records = [
            make_record("2026-09-01", 100),
            make_record("2026-09-02", 145),
            make_record("2026-09-03", 190),
            make_record("2026-09-04", 235)
        ]

        rule = {
            "id": "2",
            "host": "app-node-02",
            "min_delta_gb": 40,
            "streak_days": 2
        }

        alerts = check_daily_growth(records, rule)

        self.assertEqual(len(alerts), 1)
        self.assertIn("2026-09-03", alerts[0])

    # TEST 3: Days to full calculation
    def test_days_to_full(self):
        records = [
            make_record("2026-09-01", 700),
            make_record("2026-09-02", 750),
            make_record("2026-09-03", 800)
        ]

        rule = {
            "id": "3",
            "host": "db-prod-01",
            "lookback_days": 2,
            "max_days_left": 5
        }

        alerts = check_days_to_full(records, rule)

        self.assertEqual(len(alerts), 1)
        self.assertIn("2026-09-03", alerts[0])

    # TEST 4: No alert when growth is zero
    def test_days_to_full_zero_growth(self):
        records = [
            make_record("2026-09-01", 700),
            make_record("2026-09-02", 700),
            make_record("2026-09-03", 700)
        ]

        rule = {
            "id": "3",
            "host": "db-prod-01",
            "lookback_days": 2,
            "max_days_left": 5
        }

        alerts = check_days_to_full(records, rule)

        self.assertEqual(len(alerts), 0)

    # TEST 5: Inode divergence
    def test_inode_divergence(self):
        records = [
            make_record("2026-09-01", 500, 1000, 60),
            make_record("2026-09-02", 500, 1000, 80)
        ]

        rule = {
            "id": "4",
            "host": "app-node-02",
            "min_gap_pct": 25
        }

        alerts = check_inode_divergence(records, rule)

        self.assertEqual(len(alerts), 1)
        self.assertIn("2026-09-02", alerts[0])

    # TEST 6: CSV dates are sorted even when input is unordered
    def test_csv_date_sorting(self):
        rows = [
            ["2026-09-03", "db-prod-01", "800", "1000", "70"],
            ["2026-09-01", "db-prod-01", "700", "1000", "60"]
        ]

        with tempfile.NamedTemporaryFile(
            mode="w", newline="", delete=False, suffix=".csv"
        ) as file:
            writer = csv.writer(file)
            writer.writerow([
                "date", "host", "used_gb", "total_gb", "inode_pct"
            ])
            writer.writerows(rows)
            filename = file.name

        try:
            servers = read_disk_data(filename)
            dates = [r["date"] for r in servers["db-prod-01"]]

            self.assertEqual(
                dates,
                [date(2026, 9, 1), date(2026, 9, 3)]
            )
        finally:
            os.remove(filename)

    # TEST 7: Alerts are sorted by date and rule ID
    def test_alert_sorting(self):
        servers = {
            "db-prod-01": [
                make_record("2026-09-01", 900)
            ],
            "app-node-02": [
    make_record("2026-09-01", 900)
]
        }

        rules = [
            {
                "id": "2",
                "host": "app-node-02",
                "type": "utilization_pct",
                "threshold_pct": 80,
                "hysteresis_pct": 3
            },
            {
                "id": "1",
                "host": "db-prod-01",
                "type": "utilization_pct",
                "threshold_pct": 85,
                "hysteresis_pct": 3
            }
        ]

        alerts = evaluate_rules(servers, rules)

        self.assertEqual(len(alerts), 2)
        self.assertIn("1", alerts[0])
        self.assertIn("2", alerts[1])
    # TEST 8: Invalid CSV values are rejected
    def test_invalid_csv_value(self):
        rows = [
            ["2026-09-01", "db-prod-01", "invalid", "1000", "60"]
        ]

        with tempfile.NamedTemporaryFile(
            mode="w", newline="", delete=False, suffix=".csv"
        ) as file:
            writer = csv.writer(file)
            writer.writerow([
                "date", "host", "used_gb", "total_gb", "inode_pct"
            ])
            writer.writerows(rows)
            filename = file.name

        try:
            with self.assertRaises(ValueError):
                read_disk_data(filename)
        finally:
            os.remove(filename)
    # TEST 9: Duplicate host/date records are rejected
    def test_duplicate_host_date(self):
        rows = [
            ["2026-09-01", "db-prod-01", "700", "1000", "60"],
            ["2026-09-01", "db-prod-01", "750", "1000", "65"]
        ]

        with tempfile.NamedTemporaryFile(
            mode="w", newline="", delete=False, suffix=".csv"
        ) as file:
            writer = csv.writer(file)
            writer.writerow([
                "date", "host", "used_gb", "total_gb", "inode_pct"
            ])
            writer.writerows(rows)
            filename = file.name

        try:
            with self.assertRaises(ValueError):
                read_disk_data(filename)
        finally:
            os.remove(filename)
        # TEST 10: Missing dates should break daily growth streak
    def test_missing_date_breaks_growth_streak(self):
        records = [
            make_record("2026-09-01", 100),
            make_record("2026-09-02", 150),
            make_record("2026-09-04", 200)
        ]

        rule = {
            "id": "2",
            "host": "app-node-02",
            "min_delta_gb": 40,
            "streak_days": 2
        }

        alerts = check_daily_growth(records, rule)

        self.assertEqual(len(alerts), 0)
    # TEST 11: Sustained inode divergence should not repeat alerts
    def test_inode_divergence_no_repeated_alerts(self):
        records = [
            make_record("2026-09-01", 500, 1000, 60),
            make_record("2026-09-02", 500, 1000, 90),
            make_record("2026-09-03", 500, 1000, 95),
            make_record("2026-09-04", 500, 1000, 98)
        ]

        rule = {
            "id": "4",
            "host": "app-node-02",
            "min_gap_pct": 25
        }

        alerts = check_inode_divergence(records, rule)

        self.assertEqual(len(alerts), 1)
        self.assertIn("2026-09-02", alerts[0])

if __name__ == "__main__":
    unittest.main()

"""Tests for Towngas response normalization."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

MODEL_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "towngas"
    / "model.py"
)
SPEC = importlib.util.spec_from_file_location("towngas_model", MODEL_PATH)
assert SPEC and SPEC.loader
MODEL = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODEL
SPEC.loader.exec_module(MODEL)

as_amount = MODEL.as_amount
format_gas_usage_summary = MODEL.format_gas_usage_summary
normalize_bill = MODEL.normalize_bill
normalize_snapshot = MODEL.normalize_snapshot
parse_token_value = MODEL.parse_token_value


class ModelTests(unittest.TestCase):
    def test_amount_conversion(self) -> None:
        self.assertEqual(as_amount("￥1,234.50 元"), 1234.5)
        self.assertEqual(as_amount(12), 12.0)
        self.assertIsNone(as_amount("--"))
        self.assertIsNone(as_amount(None))

    def test_parse_token_json(self) -> None:
        self.assertEqual(
            parse_token_value(
                '{"access_token":"access-value","refresh_token":"refresh-value"}'
            ),
            ("access-value", "refresh-value"),
        )
        self.assertEqual(parse_token_value("raw-token"), ("raw-token", ""))

    def test_normalize_bill(self) -> None:
        bill = normalize_bill(
            {
                "yrMonth": "2026-11",
                "chrgSum": "8860",
                "totalUnpaidFee": "0",
                "unpaidLateFee": "0",
                "paidSum": "1000",
                "amount": "16.5",
                "currReading": "1016.5",
                "lastReading": "1000",
                "acctshCode": "ABC123",
                "stepFeeResults": [
                    {"price": "3.05", "amount": "10", "chrgSum": "3050"},
                    {"price": "3.66", "amount": "6.5", "chrgSum": "2379"},
                ],
            }
        )
        self.assertEqual(bill["amount"], 88.6)
        self.assertEqual(bill["balance_deduction"], 10.0)
        self.assertEqual(bill["gas_usage_m3"], 16.5)
        self.assertEqual(bill["unit_price_cny_per_m3"], 3.66)
        self.assertEqual(bill["unit_price_source"], "highest_applied_tier")
        self.assertEqual(bill["weighted_average_price_cny_per_m3"], 5.3697)
        self.assertEqual(len(bill["tariff_tiers"]), 2)
        self.assertEqual(bill["tariff_tiers"][1]["gas_usage_m3"], 6.5)
        self.assertEqual(bill["status"], "已结清")

    def test_unit_price_falls_back_to_average(self) -> None:
        bill = normalize_bill(
            {
                "yrMonth": "2026-11",
                "chrgSum": "8860",
                "amount": "16.5",
            }
        )
        self.assertEqual(bill["unit_price_cny_per_m3"], 5.3697)
        self.assertEqual(bill["unit_price_source"], "calculated_average")

    def test_normalize_snapshot(self) -> None:
        result = normalize_snapshot(
            account_name="Home",
            org_code="SU0105",
            subs_code="1400147431",
            account_data={
                "savingSum": "20.00",
                "fee": "100.25",
                "feeType": "2003,2004",
            },
            bill_data={
                "datas": [
                    {"yrMonth": "2026-11", "chrgSum": "8860"},
                    {"yrMonth": "2026-10", "chrgSum": "7500"},
                ]
            },
        )
        self.assertEqual(result.balance, 20.0)
        self.assertEqual(result.arrears, 100.25)
        self.assertEqual(result.fee_types, ("2003", "2004"))
        self.assertEqual(len(result.bills), 2)
        self.assertEqual(result.latest_bill["billing_month"], "2026-11")

    def test_latest_gas_bill_skips_business_fee(self) -> None:
        result = normalize_snapshot(
            account_name="Home",
            org_code="SU0105",
            subs_code="1400147431",
            account_data={},
            bill_data={
                "datas": [
                    {
                        "yrMonth": "2026-12",
                        "feeType": "B",
                        "chrgSum": "1000",
                    },
                    {
                        "yrMonth": "2026-11",
                        "feeType": "G",
                        "chrgSum": "8860",
                        "amount": "16.5",
                    },
                ]
            },
        )
        self.assertEqual(result.latest_bill["billing_month"], "2026-12")
        self.assertEqual(
            result.latest_gas_bill["billing_month"],
            "2026-11",
        )

    def test_gas_usage_summary_uses_recent_six_gas_bills(self) -> None:
        bills = [
            {
                "billing_month": f"2026-{month:02d}",
                "fee_type": "G",
                "gas_usage_m3": 38.0 + month,
                "amount": 114.76 + month,
                "weighted_average_price_cny_per_m3": 3.02,
            }
            for month in range(1, 8)
        ]
        bills.append(
            {
                "billing_month": "2026-12",
                "fee_type": "B",
                "gas_usage_m3": 1.0,
                "amount": 10.0,
                "weighted_average_price_cny_per_m3": 10.0,
            }
        )

        summary = format_gas_usage_summary(bills)
        assert summary is not None
        lines = summary.splitlines()
        self.assertEqual(len(lines), 6)
        self.assertEqual(
            lines[0],
            "202607：3.02/m³ x 45.0m³ = ￥121.76",
        )
        self.assertTrue(all("202612：" not in line for line in lines))


if __name__ == "__main__":
    unittest.main()

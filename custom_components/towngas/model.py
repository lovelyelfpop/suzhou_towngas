"""Data models and response normalization for Towngas."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
import json
import re
from typing import Any, Mapping


_AMOUNT_CLEANUP = re.compile(r"[,\s¥￥元]")


def as_amount(value: Any) -> float | None:
    """Convert a portal amount to yuan while preserving an unknown value."""
    return as_number(value, 2)


def as_number(value: Any, precision: int) -> float | None:
    """Convert a portal number while preserving an unknown value."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return round(float(value), precision)

    text = _AMOUNT_CLEANUP.sub("", str(value))
    if not text or text in {"-", "--", "暂无"}:
        return None
    try:
        return round(float(text), precision)
    except ValueError:
        return None


def _as_bill_amount(value: Any) -> float | None:
    """Convert a bill API amount from cents to yuan."""
    amount = as_amount(value)
    return None if amount is None else round(amount / 100, 2)


def parse_token_value(value: str) -> tuple[str, str]:
    """Accept either a raw access token or the portal's token JSON."""
    text = value.strip()
    if not text:
        return "", ""
    try:
        token_data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text, ""
    if not isinstance(token_data, dict):
        return text, ""
    access_token = str(
        token_data.get("access_token") or token_data.get("token") or ""
    ).strip()
    refresh_token = str(token_data.get("refresh_token") or "").strip()
    return access_token, refresh_token


def _pick(data: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return None


def _normalize_tariff_tiers(value: Any) -> list[dict[str, Any]]:
    """Normalize the portal's gas tariff tier breakdown."""
    if not isinstance(value, list):
        return []

    tiers: list[dict[str, Any]] = []
    for index, tier in enumerate(value):
        if not isinstance(tier, Mapping):
            continue
        normalized = {
            "tier": index + 1,
            "unit_price_cny_per_m3": as_number(
                _pick(tier, "price", "unitPrice"), 4
            ),
            "gas_usage_m3": as_amount(
                _pick(tier, "amount", "gasAmount", "usage")
            ),
            "amount": _as_bill_amount(
                _pick(tier, "chrgSum", "totalChrgSum", "amountFee")
            ),
        }
        tiers.append(
            {
                key: item
                for key, item in normalized.items()
                if item not in (None, "")
            }
        )
    return tiers


def _is_gas_bill(bill: Mapping[str, Any]) -> bool:
    """Return whether a normalized bill contains gas usage."""
    fee_type = bill.get("fee_type")
    if fee_type:
        return fee_type == "G"
    return (
        "gas_usage_m3" in bill
        or bool(bill.get("tariff_tiers"))
    )


def format_gas_usage_summary(
    bills: Iterable[Mapping[str, Any]],
    limit: int = 6,
) -> str | None:
    """Format recent gas bills into a compact multi-line summary."""
    gas_bills = [
        bill for bill in bills if isinstance(bill, Mapping) and _is_gas_bill(bill)
    ]
    gas_bills.sort(
        key=lambda bill: str(bill.get("billing_month", "")),
        reverse=True,
    )

    lines: list[str] = []
    for bill in gas_bills:
        billing_month = re.sub(
            r"\D", "", str(bill.get("billing_month", ""))
        )[:6]
        usage = bill.get("gas_usage_m3")
        amount = bill.get("amount")
        unit_price = bill.get(
            "weighted_average_price_cny_per_m3",
            bill.get("unit_price_cny_per_m3"),
        )
        if (
            len(billing_month) != 6
            or not isinstance(usage, (int, float))
            or not isinstance(amount, (int, float))
            or not isinstance(unit_price, (int, float))
        ):
            continue
        lines.append(
            f"{billing_month}：{unit_price:.2f}/m³ x "
            f"{usage:.1f}m³ = ￥{amount:.2f}"
        )
        if len(lines) >= limit:
            break

    return "\n".join(lines) or None


def normalize_bill(bill: Mapping[str, Any]) -> dict[str, Any]:
    """Return a compact, stable representation of one gas bill."""
    charge = _as_bill_amount(
        _pick(bill, "chrgSum", "totalChrgSum", "amountFee")
    )
    unpaid = _as_bill_amount(_pick(bill, "totalUnpaidFee", "unpaidFee"))
    late_fee = _as_bill_amount(_pick(bill, "unpaidLateFee", "lateFee"))
    balance_deduction = _as_bill_amount(
        _pick(bill, "paidSum", "balanceDeduction")
    )

    if unpaid is None:
        status = None
    elif unpaid > 0:
        status = "未结清"
    else:
        status = "已结清"

    gas_usage = as_amount(_pick(bill, "amount", "gasAmount", "usage"))
    tariff_tiers = _normalize_tariff_tiers(
        _pick(bill, "stepFeeResults", "stepFeeRes")
    )
    applied_tiers = [
        tier
        for tier in tariff_tiers
        if tier.get("unit_price_cny_per_m3") is not None
        and (tier.get("gas_usage_m3") is None or tier["gas_usage_m3"] > 0)
    ]
    weighted_unit_price = (
        as_number(charge / gas_usage, 4)
        if charge is not None and gas_usage is not None and gas_usage > 0
        else None
    )
    if applied_tiers:
        unit_price = applied_tiers[-1]["unit_price_cny_per_m3"]
        unit_price_source = "highest_applied_tier"
    else:
        unit_price = weighted_unit_price
        unit_price_source = "calculated_average" if unit_price is not None else None

    result: dict[str, Any] = {
        "billing_month": _pick(bill, "yrMonth", "billMonth", "month"),
        "fee_type": _pick(bill, "feeType", "fee_type"),
        "amount": charge,
        "unpaid_amount": unpaid,
        "late_fee": late_fee,
        "balance_deduction": balance_deduction,
        "gas_usage_m3": gas_usage,
        "unit_price_cny_per_m3": unit_price,
        "unit_price_source": unit_price_source,
        "weighted_average_price_cny_per_m3": weighted_unit_price,
        "tariff_tiers": tariff_tiers,
        "current_reading_m3": as_amount(
            _pick(bill, "currReading", "currentReading")
        ),
        "previous_reading_m3": as_amount(
            _pick(bill, "lastReading", "previousReading")
        ),
        "billing_id": _pick(bill, "acctshCode", "billCode", "id"),
        "status": status,
    }
    return {key: value for key, value in result.items() if value not in (None, "")}


@dataclass(frozen=True, slots=True)
class TowngasSnapshot:
    """Normalized data collected from the Towngas portal."""

    account_name: str
    org_code: str
    subs_code: str
    balance: float | None
    arrears: float
    fee_types: tuple[str, ...] = ()
    bills: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    @property
    def latest_bill(self) -> dict[str, Any] | None:
        return self.bills[0] if self.bills else None

    @property
    def gas_bills(self) -> tuple[dict[str, Any], ...]:
        """Return bills that contain gas usage."""
        return tuple(bill for bill in self.bills if _is_gas_bill(bill))

    @property
    def latest_gas_bill(self) -> dict[str, Any] | None:
        """Return the most recent bill that contains gas usage."""
        return self.gas_bills[0] if self.gas_bills else None


def normalize_snapshot(
    *,
    account_name: str,
    org_code: str,
    subs_code: str,
    account_data: Mapping[str, Any],
    bill_data: Mapping[str, Any],
) -> TowngasSnapshot:
    """Combine account and bill API responses into one snapshot."""
    fee_types_raw = str(_pick(account_data, "feeType", "feeTypes") or "")
    fee_types = tuple(
        item.strip()
        for item in re.split(r"[,|;]", fee_types_raw)
        if item.strip()
    )
    bills_raw = bill_data.get("datas") or []
    if not isinstance(bills_raw, list):
        bills_raw = []

    return TowngasSnapshot(
        account_name=account_name,
        org_code=org_code,
        subs_code=subs_code,
        balance=as_amount(
            _pick(account_data, "savingSum", "balance", "presaving")
        ),
        arrears=as_amount(
            _pick(account_data, "fee", "totalUnpaidFee", "arrears")
        )
        or 0.0,
        fee_types=fee_types,
        bills=tuple(
            normalize_bill(bill)
            for bill in bills_raw
            if isinstance(bill, Mapping)
        ),
    )

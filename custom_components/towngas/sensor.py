"""Sensors for the Towngas integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import TowngasConfigEntry
from .const import DOMAIN, NAME
from .coordinator import TowngasCoordinator
from .model import TowngasSnapshot, format_gas_usage_summary

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class TowngasSensorDescription(SensorEntityDescription):
    """Describe a Towngas sensor."""

    value_fn: Callable[[TowngasSnapshot], float | str | None]
    attributes_fn: Callable[[TowngasSnapshot], dict[str, Any]]


SENSORS: tuple[TowngasSensorDescription, ...] = (
    TowngasSensorDescription(
        key="account_balance",
        translation_key="account_balance",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.balance,
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "arrears": data.arrears,
            "fee_types": list(data.fee_types),
        },
    ),
    TowngasSensorDescription(
        key="arrears",
        translation_key="arrears",
        icon="mdi:cash-clock",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.arrears,
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "has_arrears": data.arrears > 0,
            "balance": data.balance,
            "fee_types": list(data.fee_types),
        },
    ),
    TowngasSensorDescription(
        key="latest_bill",
        translation_key="latest_bill",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: (
            data.latest_bill.get("amount") if data.latest_bill else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "latest_bill": data.latest_bill,
            "history": list(data.bills),
        },
    ),
    TowngasSensorDescription(
        key="bill_history",
        translation_key="bill_history",
        value_fn=lambda data: format_gas_usage_summary(data.bills),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "summary": format_gas_usage_summary(data.bills),
            "bill_count": len(data.gas_bills),
            "latest_billing_month": (
                data.latest_gas_bill.get("billing_month")
                if data.latest_gas_bill
                else None
            ),
            "latest_bill": data.latest_bill,
            "bills": list(data.bills),
        },
    ),
    TowngasSensorDescription(
        key="previous_gas_usage",
        translation_key="previous_gas_usage",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: (
            data.latest_gas_bill.get("gas_usage_m3")
            if data.latest_gas_bill
            else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "billing_month": data.latest_gas_bill.get("billing_month")
            if data.latest_gas_bill
            else None,
            "current_reading_m3": data.latest_gas_bill.get("current_reading_m3")
            if data.latest_gas_bill
            else None,
            "previous_reading_m3": data.latest_gas_bill.get("previous_reading_m3")
            if data.latest_gas_bill
            else None,
        },
    ),
    TowngasSensorDescription(
        key="previous_gas_cost",
        translation_key="previous_gas_cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: (
            data.latest_gas_bill.get("amount") if data.latest_gas_bill else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "billing_month": data.latest_gas_bill.get("billing_month")
            if data.latest_gas_bill
            else None,
            "unpaid_amount": data.latest_gas_bill.get("unpaid_amount")
            if data.latest_gas_bill
            else None,
            "late_fee": data.latest_gas_bill.get("late_fee")
            if data.latest_gas_bill
            else None,
            "balance_deduction": data.latest_gas_bill.get("balance_deduction")
            if data.latest_gas_bill
            else None,
            "status": data.latest_gas_bill.get("status")
            if data.latest_gas_bill
            else None,
        },
    ),
    TowngasSensorDescription(
        key="previous_gas_unit_price",
        translation_key="previous_gas_unit_price",
        native_unit_of_measurement="CNY/m³",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        value_fn=lambda data: (
            data.latest_gas_bill.get("unit_price_cny_per_m3")
            if data.latest_gas_bill
            else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "billing_month": data.latest_gas_bill.get("billing_month")
            if data.latest_gas_bill
            else None,
            "tariff_tiers": data.latest_gas_bill.get("tariff_tiers", [])
            if data.latest_gas_bill
            else [],
            "weighted_average_price_cny_per_m3": (
                data.latest_gas_bill.get("weighted_average_price_cny_per_m3")
                if data.latest_gas_bill
                else None
            ),
            "price_method": data.latest_gas_bill.get("unit_price_source")
            if data.latest_gas_bill
            else None,
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TowngasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Towngas sensors."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        TowngasSensor(coordinator, entry, description)
        for description in SENSORS
    )


class TowngasSensor(CoordinatorEntity[TowngasCoordinator], SensorEntity):
    """Representation of a Towngas portal value."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: TowngasSensorDescription

    def __init__(
        self,
        coordinator: TowngasCoordinator,
        entry: TowngasConfigEntry,
        description: TowngasSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        account_name = coordinator.data.account_name or NAME
        self._attr_unique_id = (
            f"{entry.data['org_code']}_{entry.data['subs_code']}_{description.key}"
        )
        self._attr_device_info = DeviceInfo(
            identifiers={
                (
                    DOMAIN,
                    f"{entry.data['org_code']}_{entry.data['subs_code']}",
                )
            },
            manufacturer="Towngas",
            model="网上营业厅",
            name=f"{NAME} {account_name}",
            serial_number=entry.data["subs_code"],
        )

    @property
    def native_value(self) -> float | str | None:
        """Return the current sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return normalized account and bill details."""
        return self.entity_description.attributes_fn(self.coordinator.data)

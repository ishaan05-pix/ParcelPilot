from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgreementOverrides:
    cancellation_fee_waived: bool = False
    sla_targets: dict[str, tuple[int, str]] = field(default_factory=dict)
    service_credit_threshold_hours: float | None = None
    service_credit_amount_inr: int | None = None
    service_credit_cap_inr: int | None = None
    service_credit_monthly_cap_inr: int | None = None


def _unit(raw: str) -> str:
    value = raw.lower().strip()
    if "business day" in value:
        return "business_days" if "days" in value else "business_day"
    if "business hour" in value:
        return "business_hours"
    if "minute" in value:
        return "minutes"
    return "hours" if "hour" in value else value


def parse_agreement_overrides(text: str | None) -> AgreementOverrides:
    if not text:
        return AgreementOverrides()
    normalized = re.sub(r"\s+", " ", text)
    targets: dict[str, tuple[int, str]] = {}
    for severity in ("P1", "P2", "P3"):
        match = re.search(
            rf"{severity}\s*:\s*(\d+)\s+(minutes?|hours?|business\s+hours?|business\s+days?)",
            normalized,
            re.IGNORECASE,
        )
        if match:
            value = int(match.group(1))
            unit = _unit(match.group(2))
            if value == 1 and unit == "hours":
                unit = "hour"
            if value == 1 and unit == "business_days":
                unit = "business_day"
            targets[severity] = (value, unit)
    threshold = re.search(r"more than\s+(\d+(?:\.\d+)?)\s+hours?\s+past", normalized, re.IGNORECASE)
    amount = re.search(r"INR\s*([\d,]+)\s+service\s+credit", normalized, re.IGNORECASE)
    # "Monthly aggregate service credits are capped at INR X" limits the month's total, not one credit.
    monthly_cap = re.search(r"monthly\s+aggregate[^.]*?capped at\s+INR\s*([\d,]+)", normalized, re.IGNORECASE)
    cap = None
    for match in re.finditer(r"capped at\s+INR\s*([\d,]+)", normalized, re.IGNORECASE):
        if monthly_cap and match.start(1) == monthly_cap.start(1):
            continue
        cap = match
        break
    return AgreementOverrides(
        cancellation_fee_waived=bool(re.search(r"BOOKED\s+shipment\s+before\s+pickup\s+with\s+no\s+cancellation\s+fee", normalized, re.IGNORECASE)),
        sla_targets=targets,
        service_credit_threshold_hours=float(threshold.group(1)) if threshold else None,
        service_credit_amount_inr=int(amount.group(1).replace(",", "")) if amount else None,
        service_credit_cap_inr=int(cap.group(1).replace(",", "")) if cap else None,
        service_credit_monthly_cap_inr=int(monthly_cap.group(1).replace(",", "")) if monthly_cap else None,
    )

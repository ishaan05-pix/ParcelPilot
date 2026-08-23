from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.domain.agreement_rules import AgreementOverrides


DEFAULT_TARGETS = {
    "Enterprise": {"P1": (30, "minutes"), "P2": (2, "hours"), "P3": (1, "business_days")},
    "Growth": {"P1": (2, "business_hours"), "P2": (4, "business_hours"), "P3": (2, "business_days")},
    "Standard": {"P1": (4, "business_hours"), "P2": (1, "business_day"), "P3": (2, "business_days")},
}


@dataclass(frozen=True)
class SLAResult:
    severity: str
    target_value: int
    target_unit: str
    elapsed_minutes: float
    breached: bool
    risk: bool
    reason: str


def target_for(plan: str, severity: str, agreement: AgreementOverrides | None = None) -> tuple[int, str, bool]:
    if agreement and severity in agreement.sla_targets:
        return agreement.sla_targets[severity] + (True,)
    value, unit = DEFAULT_TARGETS.get(plan, DEFAULT_TARGETS["Standard"])[severity]
    return value, unit, False


def calculate_sla(plan: str, severity: str, created_at: datetime, reference_time: datetime, agreement: AgreementOverrides | None = None) -> SLAResult:
    value, unit, override = target_for(plan, severity, agreement)
    elapsed = max(0.0, (reference_time - created_at).total_seconds() / 60)
    target_minutes = value
    if "hour" in unit:
        target_minutes = value * 60
    elif "day" in unit:
        target_minutes = value * 8 * 60
    breached = elapsed > target_minutes
    risk = elapsed >= target_minutes * 0.8
    reason = "Active customer agreement target applied." if override else "Current support policy plan target applied."
    return SLAResult(severity, value, unit, elapsed, breached, risk, reason)
